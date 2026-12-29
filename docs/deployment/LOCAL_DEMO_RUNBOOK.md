# ComplianceSahayak local demonstration

Run the existing services natively on Apple Silicon using repository virtual
environments, Homebrew PostgreSQL, and a same-origin proxy. The profile uses
local disk and carries no subscription cost. Build inputs and Paddle model
files must already be available offline. See [staging deployment](STAGING_RUNBOOK.md)
for separately approved staging work.

## Components and prerequisites

| Component | Default loopback port | Command managed by the demo controller |
| --- | --- | --- |
| Frontend and proxy | 8780 | Vite build with `VITE_API_BASE_URL=/api/v1`, then Uvicorn `local_demo_proxy:app` |
| PostgreSQL | 8781 | PostgreSQL 14 `initdb` and `pg_ctl`, dedicated cluster with SCRAM authentication |
| OCR | 8782 | `services/ai-ocr/ocr_service/venv/bin/python scripts/deployment/local_demo_ocr.py` serves `ocr_api.server:app` with Uvicorn |
| AI | 8783 | `services/ai-ocr/ai/venv/bin/python -m uvicorn extraction_api:app` |
| Backend | 8784 | `apps/backend/venv/bin/python -m uvicorn app.backend_api:app` |

The backend and AI environments were verified on native arm64 Python 3.14.10,
OCR on native arm64 Python 3.11.16, and the frontend on arm64 Node 26.7.0. No
Rosetta or x86-only dependency was needed on the verified Mac. Use the
repository requirements and package lock. Missing environments, frontend
packages, PostgreSQL binaries, or model files require owner-approved provisioning
before an offline start. The controller does not install dependencies.

From the repository root, use Homebrew to install any missing prerequisites
and provision each service environment. These commands require access to the
dependency repositories. Existing environments can be reused when their
Python interpreters and installed packages are usable.

```sh
brew install python@3.14 python@3.11 node postgresql@14
"$(brew --prefix python@3.14)/bin/python3.14" -m venv apps/backend/venv
apps/backend/venv/bin/python -m pip install -r apps/backend/requirements.txt
"$(brew --prefix python@3.14)/bin/python3.14" -m venv services/ai-ocr/ai/venv
services/ai-ocr/ai/venv/bin/python -m pip install -r services/ai-ocr/ai/requirements.txt
"$(brew --prefix python@3.11)/bin/python3.11" -m venv services/ai-ocr/ocr_service/venv
services/ai-ocr/ocr_service/venv/bin/python -m pip install -r services/ai-ocr/ocr_service/requirements.txt
(cd apps/frontend && npm ci)
```

The default state directory is `local/demo`, which git ignores. It must have
mode 0700. The controller refuses any other directory inside the repository
except below `local/`. It also accepts a directory outside the repository.
The controller accepts `--state`,
`--pg-bin`, and `--port`; supply options before the command and use the same
base port for every operation on that state. The base port reserves four
consecutive internal ports. Every service binds to 127.0.0.1. No existing
PostgreSQL cluster or application `.env` is used.

```sh
demo_python=apps/backend/venv/bin/python
demo_state=local/demo
mkdir -p -m 700 "$demo_state"
# Set approved_model_cache to an existing offline PaddleX cache directory.
# It contains official_models/ with the five model directories listed below.
test -d "$approved_model_cache/official_models" && test ! -e "$demo_state/models" &&
  cp -R "$approved_model_cache" "$demo_state/models"
"$demo_python" scripts/deployment/local_demo.py --state "$demo_state" init
"$demo_python" scripts/deployment/local_demo.py --state "$demo_state" start
"$demo_python" scripts/deployment/local_demo.py --state "$demo_state" seed
```

The tested cache contains `PP-LCNet_x1_0_doc_ori`, `PP-LCNet_x1_0_textline_ori`,
`PP-OCRv6_medium_det`, `PP-OCRv6_medium_rec`, and `UVDoc`. The controller checks
for their inference weights and metadata. If the cache also holds all five as
`<name>_onnx` directories, the controller runs OCR with ONNX Runtime, which is
about 2.5 times faster; otherwise it uses Paddle inference. To download the ONNX
copies into an existing cache (this needs network access once):

```sh
PADDLE_PDX_CACHE_HOME="$demo_state/models" PYTHONPATH=services/ai-ocr/ocr_service \
  services/ai-ocr/ocr_service/venv/bin/python -c \
  "from ocr_api.paddle_engine import ocr_engine; ocr_engine.initialize()"
```

Supply the same model package versions
as your OCR environment. Preserve the cache between runs. The model-source check
is disabled in this profile. Provision missing model files separately before
starting if external downloads are approved.

For an already initialized demo, retain its state, model cache, and port.
Use `start` and the existing login file.

Fresh demos load the provisional, page-cited rule catalogue ([changes and sources](../legal/CHANGES_FINAL.md)). It is not legally approved. For each rule it shows detected, not detected in these photos, or officer must verify, and the overall result stays `INCONCLUSIVE`. The officer records a separate decision. To select this catalogue for a previously initialized demo, stop it and run `adopt-provisional-ruleset` with the same state directory and port. Current assessments become stale when the version changes. Historical assessments and officer decisions remain available.

**Switching cannot be undone**: an activated version cannot be selected again. Check the database encoding first, while the demo is running:

```sh
PGPASSWORD="$("$demo_python" -c 'import json,sys; print(json.load(open(sys.argv[1]))["password"])' "$demo_state/demo.json")" \
  psql -h 127.0.0.1 -p 8781 -U demo_app -d compliance_demo -Atc 'SHOW server_encoding'
```

If the answer is not `UTF8`, do not switch; start a fresh demo with a new state directory and port. If it is `UTF8`, stop the demo and take a [backup](#backup-and-isolated-recovery) before you switch. The `8781` above is the default base port plus one.

The state contains PostgreSQL in `pg/`, all uploaded and archived images plus
stored report files in `evidence/`, model files in `models/`, the AI index in
`chroma/`, temporary request files in `tmp/`, generated frontend in `site/`,
and process logs in `logs/`. Generated database and session credentials are
stored in private `demo.json`. The separate PostgreSQL application role owns
the demo DB and has no cluster superuser privilege. The seed creates two
synthetic, independent officer accounts in an empty user table and stores
their passwords in private `demo-logins.json`. Use only that dedicated stack
for training and demonstrations. Keep both credential files private and outside
Git. Avoid displaying them in a recording or terminal transcript.

## Start, inspect, demonstrate, and stop

1. Open `http://127.0.0.1:8780`. Read the first officer's email and
   generated password from `$demo_state/demo-logins.json` in a private editor.
2. Select **New Inspection**. Upload `tests/fixtures/sample_package.jpg` and
   select **Create inspection and extract**. Wait for the dossier to open.
3. Review a declaration against its source image. Save a correction or mark
   a field missing as appropriate. Select **Assess Compliance**.
4. Choose a **Final decision** and select **Record decision**. Select
   **Lock Docket** after acknowledging an inconclusive assessment if prompted.
   Review the audit timeline and confirm that the locked record blocks edits.
5. Sign out and sign in using the second synthetic account. Verify that the
   first officer's dossier is outside the second officer's scope.

```sh
"$demo_python" scripts/deployment/local_demo.py --state "$demo_state" status
"$demo_python" scripts/deployment/local_demo.py --state "$demo_state" stop
"$demo_python" scripts/deployment/local_demo.py --state "$demo_state" restart
```

For a repeatable synthetic dossier and smoke record, run the following while
the stack is started. It creates and locks a new synthetic dossier. Use
`--inspect-only` with the same record after a restart or an isolated restore.

```sh
services/ai-ocr/ai/venv/bin/python scripts/verification/local_demo_smoke.py --port 8780 \
  --logins "$demo_state/demo-logins.json" --record "$demo_state/smoke.json"
```

Startup checks PostgreSQL queries, the backend's database/ruleset/AI readiness,
AI HTTP availability, Paddle model initialization, evidence directory I/O and
the SPA. The legacy AI legal index may be uninitialized. The officer workflow
uses extraction and the backend evaluator and does not require that index.
If initialization or migration fails, inspect local logs and preserve the
partially initialized state. Diagnose it or choose a new state directory.
There is no reset command. After taking a backup, run `migrate` while stopped
to apply a later release's migrations. If a stop times out, inspect the recorded
PID and log before intervening. The controller never escalates to a forced kill.
Failed start reports the log path and attempts graceful teardown.
On macOS the OCR launcher requests shutdown through a file in the private state
directory. This lets Uvicorn drain independently of native Paddle signal handlers.

## Security and configuration checklist

- Bind the whole stack to loopback. Only the proxy is eligible for an optional
  tunnel. The proxy uses an exact HTTP Host, ignores externally supplied
  forwarding headers, blocks raw evidence paths and API docs/probes, and
  serves authorized API responses with a no-store policy. Raw services
  and PostgreSQL have no public endpoint.
- Browser and API share the configured origin. Local HTTP sends an HttpOnly
  session cookie with SameSite=Lax and a separate CSRF cookie. The backend
  rejects wrong origins and missing CSRF tokens on protected mutations.
  HTTP loopback mode is for the local Mac. The explicit tunnel profile uses
  the existing production cookie policy and exact HTTPS CORS.
- The backend enforces 5 MiB per image and matching JPEG, PNG or WebP
  MIME, filename extension and decoded format. The proxy bounds the entire
  request body to 6 MiB including multipart overhead.
- The default demo keeps map traffic local. Map View plots valid recorded
  inspection coordinates on a blank background without requesting street tiles.
  For synthetic locations only, start or restart with `--online-map` before
  the command. This enables the standard OpenStreetMap raster tile source
  and permits its single host in the proxy image policy. OpenStreetMap gets
  the visible tile coordinates and normal browser request metadata. Use the
  default offline mode for private locations. Preserve browser caching and
  attribution and avoid bulk downloads. See the [tile usage policy](https://operations.osmfoundation.org/policies/tiles/).
- Use synthetic evidence and separate logins. Stop services when the demo
  ends. Review logs and disk space locally. Keep generated build and model
  caches and any backups on private local storage. No credential or backup
  should be committed.

## Optional Cloudflare Quick Tunnel

Only after owner approval, use an already installed `cloudflared`. Start
the local demo and, in a separate terminal, run
`cloudflared tunnel --url http://127.0.0.1:8780`. No account or token is used for
this procedure. Keep the terminal open. Copy the exact generated
`https://….trycloudflare.com` origin and restart with it.

```sh
"$demo_python" scripts/deployment/local_demo.py --state "$demo_state" \
  --origin "$approved_quick_tunnel_url" restart
```

The proxy rejects the tunnel host until the exact origin is configured. The
tunnel profile then accepts only that Host. The normal local browser URL is
unavailable in this profile. Confirm the tunnel preserves that Host and that
login, Secure cookies, CSRF, role restrictions and upload limits work at the
public HTTPS origin before sharing it. If those checks fail, stop the tunnel.
Do not use a wildcard CORS origin or point the tunnel at the internal backend
or a directory. Cloudflare Quick Tunnel is a temporary link. Anyone with the
URL may reach the login page, so keep authentication enabled and use synthetic
data only. This path does not provide private access control at Cloudflare.

End the tunnel with Ctrl+C in its terminal, then restart the demo without
`--origin` for local HTTP. Do not reuse the temporary link. The application
controller never launches `cloudflared`.

## Backup and isolated recovery

Stop the demo before taking a matched database and evidence backup. Use a new
directory below `local/backups` or outside the repository, never inside the state. The controller starts only
PostgreSQL for the dump, verifies image references, copies the full evidence
directory, and writes `SHA256.json` for the dump and archive.

```sh
backup_stamp=$(date +%Y%m%d-%H%M%S)
mkdir -p -m 700 local/backups
demo_backup="local/backups/backup-$backup_stamp"
restore_state="local/restore-$backup_stamp"
"$demo_python" scripts/deployment/local_demo.py --state "$demo_state" stop
"$demo_python" scripts/deployment/local_demo.py --state "$demo_state" backup "$demo_backup"
"$demo_python" scripts/deployment/local_demo.py --state "$restore_state" --port 8790 restore "$demo_backup"
cp -R "$demo_state/models" "$restore_state/models"
"$demo_python" scripts/deployment/local_demo.py --state "$restore_state" --port 8790 start
services/ai-ocr/ai/venv/bin/python scripts/verification/local_demo_smoke.py --port 8790 \
  --logins "$demo_state/demo-logins.json" --record "$demo_state/smoke.json" --inspect-only
"$demo_python" scripts/deployment/local_demo.py --state "$restore_state" --port 8790 stop
```

Set `demo_backup` to a new backup path and `restore_state` to a new private
state path before running these commands. Restore points the stored file paths
at the new state's evidence folder. The backup holds the database and the
evidence only: keep a private copy of `demo-logins.json` beside it. Use an unused base port and four subsequent ports. Restore refuses existing
initialized state and verifies backup hashes before creating the cluster.
PostgreSQL and evidence are restored as a pair. Dossier accounts and history
restore from the DB. Fresh cluster and session keys invalidate original
sessions, so log in again with the original officer credentials. Model cache
and frontend build are reproducible inputs and are outside the paired backup.
Keep at least two independently verified copies according to the owner's
retention requirements. Allow enough disk for the source evidence, the dump
and archive, and an isolated restore. Delete no backups until the newer copy
passes an isolated recovery drill. Protect backup files like the data they
contain.
