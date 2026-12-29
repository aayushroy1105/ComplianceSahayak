"""Operate a dedicated, persistent, loopback-only ComplianceSahayak demo."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import stat
import subprocess
import tarfile
import tempfile
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "apps/backend"
AI = ROOT / "services/ai-ocr/ai"
OCR = ROOT / "services/ai-ocr/ocr_service"
FRONTEND = ROOT / "apps/frontend"
# Ignored by git. The only place inside the repository that may hold demo data.
LOCAL = ROOT / "local"
MODEL_NAMES = ("PP-LCNet_x1_0_doc_ori", "PP-LCNet_x1_0_textline_ori",
               "PP-OCRv6_medium_det", "PP-OCRv6_medium_rec", "UVDoc")
BACKUP_FILES = ("database.dump", "evidence.tar")
LOCAL_HTTP = build_opener(ProxyHandler({}))
SERVICES = {"proxy": ("local_demo_proxy:app", 0), "backend": ("app.backend_api:app", 4),
            "ai": ("extraction_api:app", 3), "ocr": ("ocr_api.server:app", 2)}


def checksum(path):
    with path.open("rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest()


def tracked_area(path):
    """Whether a resolved path is in the repository but not below the ignored local folder."""
    return path.is_relative_to(ROOT) and (path == LOCAL or not path.is_relative_to(LOCAL))


class Demo:
    def __init__(self, args):
        self.state = args.state.expanduser().resolve()
        if tracked_area(self.state) or self.state == Path.home():
            raise RuntimeError("Choose a dedicated state directory: below local/ or outside the repository")
        self.state.mkdir(mode=0o700, parents=True, exist_ok=True)
        if stat.S_IMODE(self.state.stat().st_mode) != 0o700:
            raise RuntimeError("State directory must have mode 0700")
        self.pg_bin = args.pg_bin
        self.port = args.port
        self.origin = args.origin or f"http://127.0.0.1:{self.port}"
        if args.origin and not re.fullmatch(r"https://[a-z0-9-]+\.trycloudflare\.com", args.origin):
            raise RuntimeError("Tunnel origin must be the exact HTTPS Quick Tunnel URL")
        self.config = self.state / "demo.json"
        self.postgres = self.state / "pg"
        self.evidence = self.state / "evidence"
        self.models = self.state / "models"
        self.site = self.state / "site"
        self.pids = self.state / "pids"
        self.logs = self.state / "logs"
        if not self.config.exists() and any(p.name not in {"models", ".operation"} for p in self.state.iterdir()):
            raise RuntimeError("Use an empty demo state directory or one containing only the pre-cached models")
        if self.config.exists() and any(p.is_symlink() for p in (self.config, self.postgres, self.evidence, self.pids)):
            raise RuntimeError("Demo database, evidence and control paths must be owned directories/files")
        self.env = {key: os.environ[key] for key in ("HOME", "LANG", "LC_ALL", "USER") if key in os.environ}
        self.env.update(PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
                        PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(self.state / "tmp"))
        self.env["VITE_MAP_TILE_URL"] = "https://tile.openstreetmap.org/{z}/{x}/{y}.png" if args.online_map else ""
        if self.config.exists():
            config = json.loads(self.config.read_text())
            if config["port"] != self.port:
                raise RuntimeError("Use the port selected when this demo was initialized")
            self.env.update(
                POSTGRES_SERVER="127.0.0.1", POSTGRES_PORT=str(self.port + 1), POSTGRES_USER="demo_app",
                DEMO_DOSSIER_DELETE_ENABLED="false" if args.origin else "true",
                POSTGRES_DB="compliance_demo", POSTGRES_PASSWORD=config["password"], PGPASSWORD=config["owner_password"],
                SECRET_KEY=config["key"], DEBUG="false", MOCK_AI="false",
                AI_SERVICE_URL=self.url(3), OCR_SERVICE_URL=self.url(2), MAX_IMAGE_SIZE_MB="5",
                BACKEND_CORS_ORIGINS=json.dumps([self.origin]),
                UPLOAD_DIR=os.path.relpath(self.evidence, BACKEND),
                CHROMADB_DIR=str(self.state / "chroma"), PADDLE_PDX_CACHE_HOME=str(self.models),
                PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True", VITE_API_BASE_URL="/api/v1",
                HF_HOME=str(self.models / "huggingface"), HF_HUB_OFFLINE="1",
            )
            if args.origin:
                self.env["ENVIRONMENT"] = "production"

    def url(self, offset):
        return f"http://127.0.0.1:{self.port + offset}"

    def run(self, command, **kwargs):
        kwargs.setdefault("env", self.env)
        kwargs.setdefault("cwd", self.state)
        return subprocess.run(list(map(str, command)), check=True, **kwargs)

    def pg(self, command, *args, **kwargs):
        return self.run([self.pg_bin / command, *args], **kwargs)

    def prepare(self):
        if not self.config.exists():
            self.config.write_text(json.dumps({"port": self.port, "password": secrets.token_urlsafe(32),
                                               "owner_password": secrets.token_urlsafe(32),
                                               "key": secrets.token_urlsafe(48)}))
            return False
        return True

    def postgres_running(self):
        result = subprocess.run([self.pg_bin / "pg_ctl", "-D", self.postgres, "status"],
                                cwd=self.state, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode not in {0, 3, 4}:
            raise RuntimeError("Could not determine demo PostgreSQL status")
        return result.returncode == 0

    def start_postgres(self):
        self.require_free_port(self.port + 1)
        self.pg("pg_ctl", "-D", self.postgres, "-l", self.logs / "postgres.log", "-w", "start",
                "-o", f"-h 127.0.0.1 -p {self.port + 1} -k ''", stdout=subprocess.DEVNULL)

    @staticmethod
    def require_free_port(port):
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                listener.bind(("127.0.0.1", port))
            except OSError as error:
                raise RuntimeError(f"Loopback port {port} is unavailable") from error

    def stop_postgres(self):
        if self.postgres_running():
            self.pg("pg_ctl", "-D", self.postgres, "-m", "fast", "-w", "stop")

    def libpq(self):
        return ["-h", "127.0.0.1", "-p", str(self.port + 1), "-U", "demo_owner"]

    def initialize(self, restore_from=None):
        if self.postgres.exists():
            raise RuntimeError("Demo cluster already exists")
        for path in (self.evidence, self.logs, self.pids, self.state / "tmp"):
            path.mkdir(exist_ok=True)
        password = self.state / ".initial-password"
        password.write_text(self.env["PGPASSWORD"] + "\n")
        try:
            # Without a locale in the environment initdb picks SQL_ASCII, which cannot hold OCR or rule text.
            self.pg("initdb", "-D", self.postgres, "-U", "demo_owner", "-A", "scram-sha-256",
                    "--encoding=UTF8", "--locale=C", "--pwfile", password, stdout=subprocess.DEVNULL)
        finally:
            password.unlink(missing_ok=True)
        self.start_postgres()
        try:
            password_sql = "CREATE ROLE demo_app LOGIN PASSWORD '" + self.env["POSTGRES_PASSWORD"] + "'"
            self.pg("psql", *self.libpq(), "-Xq", "-d", "postgres", "-v", "ON_ERROR_STOP=1",
                    input=password_sql, text=True, stderr=subprocess.DEVNULL)
            self.pg("createdb", *self.libpq(), "-O", "demo_app", "compliance_demo")
            if restore_from:
                self.pg("pg_restore", *self.libpq(), "--exit-on-error", "-d", "compliance_demo",
                        restore_from / "database.dump")
                self.relocate_stored_paths()
                with tarfile.open(restore_from / "evidence.tar") as archive:
                    archive.extractall(self.evidence, filter=lambda member, dest: self.safe_member(member, dest))
                self.verify_evidence()
            else:
                self.migrate()
                self.select_provisional_ruleset()
        finally:
            self.stop_postgres()

    def python(self, project, *args, **kwargs):
        command = [project / "venv/bin/python", *args]
        return self.run(command, **kwargs)

    def migrate(self):
        self.python(BACKEND, "-m", "alembic", "-c", BACKEND / "alembic.ini", "upgrade", "head",
                    env={**self.env, "PYTHONPATH": str(BACKEND)})

    def adopt_provisional_ruleset(self):
        self.offline()
        self.start_postgres()
        try:
            self.select_provisional_ruleset()
        finally:
            self.stop_postgres()

    def select_provisional_ruleset(self):
        self.python(BACKEND, "-m", "app.services.legal_ruleset", "--activate", "--gazette-review",
                    env={**self.env, "PYTHONPATH": str(BACKEND)})

    def identity(self, pid):
        result = subprocess.run(["/bin/ps", "-p", str(pid), "-o", "stat=,lstart="],
                                capture_output=True, text=True)
        fields = result.stdout.split(maxsplit=1)
        return fields[1].strip() if len(fields) == 2 and not fields[0].startswith("Z") else ""

    def service(self, name, project, extra_path=()):
        module, offset = SERVICES[name]
        path = os.pathsep.join(map(str, (project, *extra_path)))
        environment = {key: value for key, value in self.env.items() if key != "PGPASSWORD"}
        if name != "backend":
            for key in ("POSTGRES_PASSWORD", "SECRET_KEY"):
                environment.pop(key, None)
        if name == "ocr":
            stop_file = self.state / ".stop-ocr"
            stop_file.unlink(missing_ok=True)
            command = [ROOT / "scripts/deployment/local_demo_ocr.py", str(self.port + offset), stop_file]
        else:
            command = ["-m", "uvicorn", module, "--host", "127.0.0.1", "--port", str(self.port + offset),
                       "--no-proxy-headers", "--no-access-log", "--timeout-graceful-shutdown", "20"]
        with (self.logs / f"{name}.log").open("ab") as log:
            proc = subprocess.Popen(
                [project / "venv/bin/python", *command],
                env={**environment, "PYTHONPATH": path, "DEMO_SITE": str(self.site),
                     "DEMO_ORIGIN": self.origin, "DEMO_BACKEND": self.url(4)},
                cwd=self.state, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        (self.pids / name).write_text(json.dumps([proc.pid, self.identity(proc.pid)]))
        return proc

    def probe(self, offset, endpoint, key=None, expected=None, frontend=False):
        from urllib.request import Request
        headers = {"Host": self.origin.split("://", 1)[1]} if frontend else {}
        with LOCAL_HTTP.open(Request(self.url(offset) + endpoint, headers=headers), timeout=6) as result:
            body = result.read()
            return (b"<html" in body.lower() if frontend else
                    json.loads(body).get(key) == expected if key else result.status == 200)

    def wait(self, name, process, *probe, **kwargs):
        deadline = time.monotonic() + 90
        while process.poll() is None and time.monotonic() < deadline:
            try:
                if self.probe(*probe, **kwargs):
                    return
            except (URLError, OSError, ValueError):
                pass
            time.sleep(1)
        raise RuntimeError(f"{name} unavailable. Inspect {self.logs / (name + '.log')}")

    def start(self):
        if self.postgres_running() or any(self.pids.iterdir()):
            raise RuntimeError("Demo has running or recorded processes. Run status or stop first")
        # ONNX Runtime is about 2.5 times faster. A cache that only holds Paddle weights still works.
        cache = self.models / "official_models"
        onnx = all((cache / f"{name}_onnx" / "inference.onnx").is_file() for name in MODEL_NAMES)
        self.env["OCR_ENGINE"] = "onnxruntime" if onnx else "paddle"
        # The vision model is optional: on only when its files and its venv are both there.
        vision = self.models / "vision"
        if (vision / "config.json").is_file() and (ROOT / "services/ai-ocr/vlm/venv/bin/python").is_file():
            self.env["VLM_MODEL_DIR"] = str(vision)
        suffix, files = ("_onnx", ("inference.onnx", "inference.yml")) if onnx else (
            "", ("inference.pdiparams", "inference.json", "inference.yml"))
        for name in MODEL_NAMES:
            if not all((cache / f"{name}{suffix}" / file).is_file() for file in files):
                raise RuntimeError(f"Missing offline Paddle model: {name}{suffix}")
        for project in (BACKEND, AI, OCR):
            if not (project / "venv/bin/python").is_file():
                raise RuntimeError(f"Missing project virtual environment: {project}")
        for offset in (0, 2, 3, 4):
            self.require_free_port(self.port + offset)
        self.run([FRONTEND / "node_modules/.bin/vite", "build", FRONTEND,
                  "--config", FRONTEND / "vite.config.ts", "--outDir", self.site, "--emptyOutDir"],
                 stdout=subprocess.DEVNULL)
        try:
            self.start_postgres()
            self.pg("psql", *self.libpq(), "-X", "-d", "compliance_demo", "-Atc", "SELECT 1",
                    stdout=subprocess.DEVNULL)
            ocr = self.service("ocr", OCR)
            self.wait("ocr", ocr, 2, "/health", "model_initialized", True)
            ai = self.service("ai", AI, (AI.parent,))
            self.wait("ai", ai, 3, "/health")
            backend = self.service("backend", BACKEND)
            self.wait("backend", backend, 4, "/api/v1/ready", "status", "ready")
            proxy = self.service("proxy", BACKEND, (Path(__file__).resolve().parent,))
            self.wait("proxy", proxy, 0, "/", frontend=True)
            self.status()
        except BaseException:
            self.stop()
            raise

    def stop(self):
        for name, (module, offset) in SERVICES.items():
            marker = self.pids / name
            if not marker.exists():
                continue
            pid, identity = json.loads(marker.read_text())
            if identity and self.identity(pid) == identity:
                command = subprocess.run(["/bin/ps", "-ww", "-p", str(pid), "-o", "command="],
                                         capture_output=True, text=True).stdout
                signature = f"-m uvicorn {module} --host 127.0.0.1 --port {self.port + offset} "
                if name == "ocr":
                    signature = f"local_demo_ocr.py {self.port + offset} "
                if signature not in command:
                    raise RuntimeError(f"Recorded {name} PID has an unexpected command; inspect before stopping")
                if name == "ocr":
                    (self.state / ".stop-ocr").touch()
                else:
                    os.kill(pid, signal.SIGTERM)
                deadline = time.monotonic() + 45
                while self.identity(pid) == identity and time.monotonic() < deadline:
                    time.sleep(0.2)
                if self.identity(pid) == identity:
                    raise RuntimeError(f"{name} did not stop gracefully; PID {pid}")
            marker.unlink()
        self.stop_postgres()

    def status(self):
        checks = {"PostgreSQL": self.postgres_running(), "storage": False}
        if checks["PostgreSQL"]:
            result = subprocess.run([self.pg_bin / "psql", *self.libpq(), "-XAt", "-d", "compliance_demo",
                                     "-c", "SELECT 1"], env=self.env, capture_output=True, timeout=6)
            checks["PostgreSQL"] = result.returncode == 0 and result.stdout.strip() == b"1"
        try:
            probe = self.evidence / f".probe-{secrets.token_hex(12)}"
            with probe.open("xb") as stream:
                stream.write(b"local-demo")
            try:
                checks["storage"] = probe.read_bytes() == b"local-demo"
            finally:
                probe.unlink()
        except OSError:
            pass
        for label, args in (("frontend", (0, "/")), ("backend", (4, "/api/v1/ready", "status", "ready")),
                            ("AI", (3, "/health")), ("OCR", (2, "/health", "model_initialized", True))):
            try:
                checks[label] = self.probe(*args, frontend=label == "frontend")
            except (URLError, OSError, ValueError):
                checks[label] = False
        print(json.dumps(checks))
        if not all(checks.values()):
            raise RuntimeError("One or more demo dependencies are unavailable")
        print(f"Demo ready. Browser origin: {self.origin}")

    def seed(self):
        self.python(BACKEND, ROOT / "scripts/deployment/local_demo_seed.py", self.state,
                    env={**self.env, "PYTHONPATH": str(BACKEND)})

    @staticmethod
    def safe_member(member, destination):
        if not (member.isfile() or member.isdir()):
            raise RuntimeError("Backup contains an unsupported evidence entry")
        return tarfile.data_filter(member, destination)

    def relocate_stored_paths(self):
        """Point stored file paths at this state's evidence folder; a backup keeps the old folder's."""
        sql = "".join(f"UPDATE {table} SET {column} = :'prefix' || regexp_replace({column}, '^.*/', '');"
                      for table, column in (("inspection_images", "storage_path"), ("reports", "report_path")))
        self.pg("psql", *self.libpq(), "-Xq", "-d", "compliance_demo", "-v", "ON_ERROR_STOP=1",
                "-v", f"prefix={self.env['UPLOAD_DIR']}/", "--single-transaction", input=sql, text=True)

    def verify_evidence(self):
        count = self.pg("psql", *self.libpq(), "-XAt", "-d", "compliance_demo",
                        "-c", "SELECT count(*) FROM inspection_images", capture_output=True, text=True)
        if count.stdout.strip() == "0":
            return
        self.python(BACKEND, ROOT / "scripts/verification/check_restored_evidence.py",
                    "--database", "compliance_demo", "--uploads", self.evidence,
                    env={**self.env, "PATH": f"{self.pg_bin}:{self.env['PATH']}",
                         "PGHOST": "127.0.0.1", "PGPORT": str(self.port + 1), "PGUSER": "demo_owner"})

    def offline(self):
        if self.postgres_running() or any(self.pids.iterdir()):
            raise RuntimeError("Stop the demo before running this operation")

    def backup(self, destination):
        self.offline()
        destination = destination.resolve()
        if destination.is_relative_to(self.state) or tracked_area(destination) or destination.exists():
            raise RuntimeError("Backup destination must be a new directory outside demo state, below local/ "
                               "or outside the repository")
        with tempfile.TemporaryDirectory(prefix=".demo-backup-", dir=destination.parent) as tmp:
            work = Path(tmp)
            self.start_postgres()
            try:
                self.verify_evidence()
                self.pg("pg_dump", *self.libpq(), "-Fc", "-f", work / "database.dump", "compliance_demo")
            finally:
                self.stop_postgres()
            with tarfile.open(work / "evidence.tar", "w") as archive:
                for path in sorted(self.evidence.rglob("*")):
                    if path.is_symlink() or not (path.is_file() or path.is_dir()):
                        raise RuntimeError("Unsupported evidence storage entry")
                    archive.add(path, arcname=path.relative_to(self.evidence), recursive=False)
            (work / "SHA256.json").write_text(json.dumps({name: checksum(work / name) for name in BACKUP_FILES}))
            work.rename(destination)
        print(f"Backup verified and written to {destination}")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, default=LOCAL / "demo")
    parser.add_argument("--port", type=int, default=8780)
    parser.add_argument("--pg-bin", type=Path, default=Path("/opt/homebrew/opt/postgresql@14/bin"))
    parser.add_argument("--online-map", action="store_true", help="Enable OpenStreetMap tiles for synthetic locations")
    parser.add_argument("--origin", help="Exact HTTPS Quick Tunnel origin, after a separately approved tunnel")
    parser.add_argument("command", choices=("init", "start", "stop", "restart", "status", "seed", "migrate",
                                            "backup", "restore", "adopt-provisional-ruleset"))
    parser.add_argument("archive", type=Path, nargs="?")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65531:
        parser.error("Base port must leave room for four subsequent loopback ports")
    if (args.archive is not None) != (args.command in {"backup", "restore"}):
        parser.error("Supply an archive directory for backup or restore")
    try:
        demo = Demo(args)
        with (demo.state / ".operation").open("a") as guard:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if args.command in {"init", "restore"}:
                source = None
                if args.command == "restore":
                    if demo.config.exists():
                        raise RuntimeError("Restore requires a new isolated demo state directory")
                    source = args.archive.resolve()
                    manifest = json.loads((source / "SHA256.json").read_text())
                    if any(checksum(source / name) != manifest.get(name) for name in BACKUP_FILES):
                        raise RuntimeError("Backup checksum mismatch")
                if not demo.prepare():
                    demo = Demo(args)
                demo.initialize(source)
            else:
                if not demo.config.exists() or not (demo.postgres / "PG_VERSION").is_file():
                    raise RuntimeError("Initialize a dedicated demo first")
                if args.command == "restart":
                    demo.stop()
                    demo.start()
                elif args.command == "backup":
                    demo.backup(args.archive)
                elif args.command == "migrate":
                    demo.offline()
                    demo.start_postgres()
                    try:
                        demo.migrate()
                    finally:
                        demo.stop_postgres()
                elif args.command == "adopt-provisional-ruleset":
                    demo.adopt_provisional_ruleset()
                else:
                    getattr(demo, args.command)()
    except (RuntimeError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Local demo: {error}\n")


if __name__ == "__main__":
    main()
