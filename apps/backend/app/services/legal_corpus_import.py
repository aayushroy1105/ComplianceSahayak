"""Offline persistence of the accepted Pass 1.1 legal research release."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from uuid import NAMESPACE_URL, uuid5
from zipfile import BadZipFile, ZipFile

from sqlalchemy import create_engine, or_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from app.models import legal_corpus as db
from app.services.legal_source_store import LegalSourceStore


ROOT = Path(__file__).resolve().parents[4]
ACCEPTED = "c1c297405f1b6455a26093cc6b02ebd95cd8a3c7b40a3bd748dd505f5a727900"
FORMAT = "compliancesahayak-legal-research/v1"
ACTOR_VERSION = "legal-corpus-persistence/1"
DISPOSABLE_MARKER = "ComplianceSahayak disposable legal corpus"
KINDS = dict(SRC="source", PROV="provision", OBL="obligation", AMD="amendment", EXM="exemption", UQ="question")
PROJECTIONS = {
    "provision": ("canonical_provisions.jsonl", "provision_id"),
    "obligation": ("canonical_obligations.json", "obligation_id"),
    "amendment": ("canonical_amendments.json", "amendment_id"),
    "exemption": ("canonical_exemptions.json", "exemption_id"),
    "evidence": ("canonical_evidence.json", "obligation_id"),
}
EXPECTED = dict(source=41, page=196, provision=181, obligation=23, amendment=19, exemption=11,
                evidence=23, hindi=36, question=6, quarantine=79, overlay=79, applicability=1)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(content):
    return sha256(content).hexdigest()


def canonical(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode()


def relative(path):
    require(not any(char in path for char in ("\\", ":", "\x00"))
            and all(part not in ("", ".", "..") for part in path.split("/")), f"Unsafe artifact path: {path!r}")
    return path


def read_tree(root):
    require(root.is_dir() and not root.is_symlink(), f"Invalid input directory: {root}")
    result = {}
    for p in root.rglob("*"):
        require(not p.is_symlink(), f"Input symlink: {p}")
        if not p.is_dir():
            require(p.is_file(), f"Non-regular input: {p}")
            result[relative(p.relative_to(root).as_posix())] = p.read_bytes()
    return result


def verify_inputs(staging, package, archive, repository):
    outputs = read_tree(staging)
    manifest = json.loads(outputs["release_manifest.json"])
    require(outputs["release_manifest.json"] == canonical(manifest), "Release manifest bytes are not canonical")
    body = {key: value for key, value in manifest.items() if key != "release_sha256"}
    require(manifest["release_sha256"] == digest(canonical(body)) == ACCEPTED, "Unexpected release SHA-256")
    require(manifest["format"] == FORMAT and manifest["classification"] == "RESEARCH_CANDIDATE"
            and manifest["activation_supported"] is False, "Unexpected release format or classification")
    require({name: digest(data) for name, data in outputs.items() if name != "release_manifest.json"}
            == manifest["output_sha256"], "Staged release outputs differ from manifest")
    originals = read_tree(package)
    require({name: digest(data) for name, data in originals.items()} == manifest["package_member_sha256"],
            "Original package differs from manifest")
    with ZipFile(archive) as zip_file:
        names = [item.filename for item in zip_file.infolist() if not item.is_dir()]
        require(len(names) == len(set(names)) and set(names) == {f"{package.name}/{p}" for p in originals},
                "ZIP paths differ from original package")
        require(all(zip_file.read(f"{package.name}/{p}") == data for p, data in originals.items()),
                "ZIP bytes differ from original package")
    supplemental = {}
    for row in manifest["supplemental_sources"]:
        name = relative(row["repository_path"])
        path = repository / name
        require(path.resolve().is_relative_to(repository), f"Supplemental artifact outside repository: {name}")
        data = path.read_bytes()
        require(digest(data) == row["sha256"], f"Supplemental artifact hash mismatch: {name}")
        supplemental[name] = data
    return manifest, outputs, originals, supplemental


def materialize(manifest, outputs, originals, supplemental):
    records = []
    edges = set()
    artifact_links = set()

    def add(kind, ident, original, normalized=None):
        records.append(dict(kind=kind, record_id=ident, original=original, normalized=normalized or {}))

    def edge(kind, ident, relation, target_kind, target_id):
        edges.add((kind, ident, relation, target_kind, target_id))

    def link(kind, ident, role, path):
        artifact_links.add((kind, ident, role, path))

    def source_page(sid, number):
        return f"{sid}:{number}"

    objects = {}
    membership = {}
    for namespace, files in (("package", originals), ("release", outputs), ("supplemental", supplemental)):
        for path, data in files.items():
            checksum = digest(data)
            objects.setdefault(checksum, data)
            membership[f"{namespace}/{path}"] = checksum

    validation = json.loads(outputs["import_validation_report.json"])
    require(validation["qualified_legal_approvals"] == validation["executable_predicates"] == 0
            and validation["status"] == "VALIDATED_WITH_QUARANTINE", "Release has unexpected approval or validation status")
    crosswalk = {row["source_id"]: row for row in json.loads(outputs["source_crosswalk.json"])}
    for row in json.loads(originals["source_manifest.json"]):
        key = row["source_id"]
        mapped = crosswalk[key]
        path = "package/source_documents/" + relative(row["relative_path"])
        require(membership[path] == mapped["sha256"] == row["sha256"]
                and len(objects[row["sha256"]]) == row["file_size"]
                and mapped["repository_matches"], f"Source integrity mismatch: {key}")
        add("source", key, row, mapped)
        link("source", key, "PDF", path)
    for row in json.loads(outputs["page_provenance.json"]):
        sid = row["source_id"]
        number = row["pdf_page_index"]
        key = source_page(sid, number)
        add("page", key, row["original"], {k: v for k, v in row.items() if k != "original"})
        edge("page", key, "PAGE_OF", "source", sid)
        for field, relation in (("direct_provision_ids", "DIRECT_CITATION"), ("counterpart_provision_ids", "COUNTERPART_CITATION")):
            for target in row[field]:
                edge("page", key, relation, "provision", target)
        for artifact in row["text_artifacts"]:
            require(membership["package/" + artifact["path"]] == artifact["sha256"], f"Page text hash mismatch: {key}")
            link("page", key, "SELECTED_TEXT" if artifact["path"] == row["selected_text_path"] else "ALTERNATE_TEXT",
                 "package/" + artifact["path"])
    for kind, (filename, id_field) in PROJECTIONS.items():
        content = outputs[filename]
        rows = [json.loads(line) for line in content.splitlines()] if filename.endswith(".jsonl") else json.loads(content)
        for view in rows:
            row = view["original"]
            key = row[id_field]
            add(kind, key, row, view["normalized"])
            for target in row.get("linked_provision_ids", []):
                edge(kind, key, "LINKED_PROVISION", "provision", target)
            if kind == "evidence":
                edge(kind, key, "EVIDENCE_FOR", "obligation", key)
            if kind == "amendment":
                for field, relation in (("original_provision_id", "ASSERTED_PREDECESSOR"),
                                        ("amending_provision_id", "AMENDING_PROVISION")):
                    edge(kind, key, relation, "provision", row[field])
                for citation in row["source_references"]:
                    sid, _, pages = citation.partition(":p")
                    ends = [int(n) for n in pages.split("-")]
                    for n in range(ends[0], ends[-1] + 1):
                        edge(kind, key, "AMENDMENT_CITATION", "page", source_page(sid, n))
    for row in json.loads(outputs["hindi_comparison.json"]):
        key = source_page("SRC-029", row["hindi_page_index"])
        add("hindi", key, row)
        edge("hindi", key, "HINDI_PAGE", "page", key)
        for number in row["english_page_indices"]:
            edge("hindi", key, "ENGLISH_COUNTERPART", "page", source_page("SRC-029", number))
        for provision in row["linked_provision_ids"]:
            edge("hindi", key, "ALIGNED_PROVISION", "provision", provision)
        if row["unresolved_question_id"]:
            edge("hindi", key, "REVIEW_QUESTION", "question", row["unresolved_question_id"])
    questions = json.loads(outputs["unresolved_questions.json"])
    require({row["question_id"] for row in questions if row["status"] == "OPEN"} == {f"UQ-{n:03}" for n in range(1, 7)},
            "Open legal questions differ from the accepted release")
    for row in questions:
        key = row["question_id"]
        add("question", key, {"section": row["original_section"]}, {k: v for k, v in row.items() if k != "original_section"})
        for target in row["linked_record_ids"]:
            edge("question", key, "QUESTION_ABOUT", KINDS[target.split("-")[0]], target)
        for source in row.get("supplemental_sources", []):
            link("question", key, "SUPPLEMENTAL_SOURCE", "supplemental/" + source["repository_path"])
    overlay = json.loads(outputs["proposed_overlay.json"])
    require(overlay["applied"] is False, "Proposed overlay is already applied")
    for kind, filename in (("quarantine", "quarantine_inventory.json"), ("overlay", "proposed_overlay.json")):
        for row in json.loads(outputs[filename])["entries"]:
            key = row["issue_id"]
            add(kind, key, row, {"applied": False})
            if kind == "overlay":
                edge(kind, key, "PROPOSED_FOR", "quarantine", key)
            for ref in row["references"]:
                if ref.get("provision_id"):
                    edge(kind, key, "REVIEW_CITATION", "provision", ref["provision_id"])
                for number in ref["pdf_pages"]:
                    edge(kind, key, "REVIEW_PAGE", "page", source_page(ref["source_id"], number))
    add("applicability", "matrix", json.loads(outputs["applicability_matrix.json"]))
    counts = dict(Counter(row["kind"] for row in records))
    require(counts == EXPECTED, f"Unexpected research record inventory: {counts}")
    identity = uuid5(NAMESPACE_URL, "compliancesahayak:legal-corpus:" + manifest["release_sha256"])
    release = dict(id=identity, sha256=manifest["release_sha256"], package_sha256=digest(canonical(manifest["package_member_sha256"])),
                   format=manifest["format"], classification=manifest["classification"], activation_supported=False,
                   importer_version=ACTOR_VERSION, manifest=manifest, validation=validation)
    tables = {
        db.member: [dict(path=path, sha256=checksum) for path, checksum in sorted(membership.items())],
        db.record: records,
        db.edge: [dict(zip(("from_kind", "from_id", "relation", "to_kind", "to_id"), fields)) for fields in sorted(edges)],
        db.record_artifact: [dict(zip(("record_kind", "record_id", "role", "artifact_path"), fields))
                             for fields in sorted(artifact_links)],
    }
    return release, objects, tables, counts


def disposable_url(value):
    url = make_url(value)
    require(url.drivername == "postgresql+psycopg2" and url.host == "127.0.0.1"
            and url.port is not None and url.port >= 49152 and url.username and not url.query
            and re.fullmatch(r"corpus_pass2_[a-z0-9_]+", url.database or ""),
            "Use an explicit loopback disposable corpus_pass2_* PostgreSQL target on a high port")
    return url


def assert_target(connection, url):
    current = connection.execute(text("""SELECT current_database(), inet_server_port(),
                                 shobj_description(oid, 'pg_database') FROM pg_database
                                 WHERE datname = current_database()""")).one()
    require(tuple(current) == (url.database, url.port, DISPOSABLE_MARKER), "Disposable database identity check failed")


def persist(url, store, material, actor):
    url = disposable_url(url)
    require(bool(actor.strip()), "Import actor required")
    release, objects, tables, counts = material
    key = release["id"]
    engine = create_engine(url)
    try:
        with engine.begin() as conn:
            assert_target(conn, url)
            conn.execute(text("SELECT pg_advisory_xact_lock(844721, 2)"))
            previous = conn.execute(select(db.release).where(or_(db.release.c.id == key,
                                                                  db.release.c.sha256 == release["sha256"]))).mappings().all()
            require(not previous or (len(previous) == 1 and all(previous[0][field] == value for field, value in release.items())),
                    "Conflicting legal corpus release identity or digest")
            for checksum, content in sorted(objects.items()):
                if previous:
                    store.read(checksum)
                else:
                    store.put(checksum, content)
            artifacts = {checksum: len(content) for checksum, content in objects.items()}
            if not previous:
                conn.execute(insert(db.artifact).on_conflict_do_nothing(), [
                    dict(sha256=checksum, byte_count=size) for checksum, size in sorted(artifacts.items())])
            require(dict(conn.execute(select(db.artifact.c.sha256, db.artifact.c.byte_count)
                                      .where(db.artifact.c.sha256.in_(artifacts))).tuples().all()) == artifacts,
                    "Stored artifact metadata disagrees with verified bytes")
            for table, rows in tables.items():
                if previous:
                    columns = [column for column in table.c if column.name != "release_id"]
                    stored = conn.execute(select(*columns).where(table.c.release_id == key)).mappings()
                    require(sorted(canonical(dict(row)) for row in stored) == sorted(canonical(row) for row in rows),
                            f"Conflicting persisted release content: {table.name}")
                elif rows:
                    conn.execute(table.insert(), [{**row, "release_id": key} for row in rows])
            if not previous:
                conn.execute(db.release.insert(), {**release, "imported_by": actor})
        return dict(status="REPLAY_VERIFIED" if previous else "IMPORTED", release_id=str(key),
                    release_sha256=release["sha256"], records=counts, verified_artifacts=len(objects),
                    artifact_memberships=len(tables[db.member]), typed_edges=len(tables[db.edge]),
                    record_artifact_links=len(tables[db.record_artifact]), review_events_created=0)
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--actor", required=True)
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--zip", type=Path, required=True)
    default = Path.home() / "Library/Application Support/ComplianceSahayak/legal-sources"
    parser.add_argument("--store", type=Path, default=Path(os.environ.get("COMPLIANCESAHAYAK_LEGAL_SOURCE_STORE", default)))
    args = parser.parse_args()
    try:
        url = disposable_url(args.database_url)
        store = LegalSourceStore(args.store)
        protected = (ROOT.parent, Path.home() / "Downloads", Path.home() / "Rules", args.staging, args.package, args.zip)
        require(all(not store.root.is_relative_to(p.resolve()) and not p.resolve().is_relative_to(store.root) for p in protected),
                "Legal artifact store overlaps a protected input or repository path")
        verified = verify_inputs(args.staging, args.package, args.zip, ROOT)
        result = persist(url, store, materialize(*verified), args.actor)
    except (ValueError, OSError, KeyError, BadZipFile) as error:
        parser.exit(1, json.dumps({"status": "REJECTED", "error": str(error)}) + "\n")
    except SQLAlchemyError as error:
        cause = getattr(error, "orig", None)
        detail = getattr(getattr(cause, "diag", None), "message_primary", None)
        parser.exit(1, json.dumps({"status": "REJECTED", "error": detail or type(error).__name__}) + "\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
