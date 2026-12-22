"""Local content-addressed storage for legal source and release artifacts."""

import os
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile
from hashlib import sha256


class LegalSourceStore:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def path(self, digest: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("Invalid legal artifact SHA-256")
        return self.root / digest

    def read(self, digest: str) -> bytes:
        target = self.path(digest)
        try:
            fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    raise ValueError(f"Legal artifact is not a regular file: {digest}")
                content = stream.read()
        except OSError as error:
            raise ValueError(f"Legal artifact unavailable: {digest}") from error
        if sha256(content).hexdigest() != digest:
            raise ValueError(f"Legal artifact corrupted: {digest}")
        return content

    def put(self, digest: str, content: bytes) -> None:
        target = self.path(digest)
        if sha256(content).hexdigest() != digest:
            raise ValueError(f"Legal artifact input hash mismatch: {digest}")
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not target.exists():
            with NamedTemporaryFile(dir=self.root) as temp:
                temp.write(content)
                temp.flush()
                os.fsync(temp.fileno())
                try:
                    os.link(temp.name, target)
                except FileExistsError:  # Another importer published the same hash.
                    pass
        self.read(digest)
        # Commit database references only after the directory entry is durable.
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
