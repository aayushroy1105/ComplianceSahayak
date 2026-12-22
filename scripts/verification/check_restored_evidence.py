"""Verify all referenced active and archived files after restoring a dossier database."""
import argparse
import csv
import hashlib
import io
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, help="Disposable restored database name (use libpq environment settings)")
    parser.add_argument("--uploads", required=True, type=Path, help="Restored UPLOAD_DIR")
    parser.add_argument("--original-uploads", type=Path, help="Original absolute UPLOAD_DIR if it changed during the drill")
    args = parser.parse_args()
    if not args.uploads.is_dir():
        parser.error("Restored upload directory does not exist")
    if not args.database.replace("_", "").isalnum():
        parser.error("Provide a database name, without connection parameters")
    rows = subprocess.run(
        ["psql", "-X", "--set=ON_ERROR_STOP=1", "--dbname", args.database, "--csv", "--command",
         "SELECT storage_path, file_size, checksum, archived_revision FROM inspection_images ORDER BY id"],
        capture_output=True, text=True,
    )
    if rows.returncode:
        raise SystemExit("Could not query restored image records")
    total = archived = unverified = failures = 0
    root = args.uploads.resolve()
    original = (args.original_uploads or root).resolve()
    for row in csv.DictReader(io.StringIO(rows.stdout)):
        total += 1
        archived += bool(row["archived_revision"])
        stored = Path(row["storage_path"])
        if stored.is_absolute() and stored.parent != original:
            failures += 1
            continue
        target = root / stored.name
        if target.is_symlink() or not target.is_file() or target.stat().st_size != int(row["file_size"]):
            failures += 1
            continue
        if row["checksum"]:
            digest = hashlib.sha256()
            with target.open("rb") as content:
                for chunk in iter(lambda: content.read(1024 * 1024), b""):
                    digest.update(chunk)
            failures += digest.hexdigest() != row["checksum"]
        else:
            unverified += 1
    print(f"Images {total}, archived {archived}, size-only {unverified}, failures {failures}")
    if failures or not total:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
