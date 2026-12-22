"""Read-only corpus review and provenance for existing bounded candidate checks."""

from base64 import b64encode
from collections import Counter, defaultdict
from hashlib import sha256
import os
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.models import legal_corpus as corpus
from app.services.legal_corpus_import import FORMAT, canonical, materialize
from app.services.legal_source_store import LegalSourceStore


# These links identify text only. They do not establish operative legal effect.
SUPPORTED = {"retail-origin": "PROV-0142", "retail-product-name": "PROV-0027"}
REVIEW_LINKS = {
    "online-loose-commodities": ("PROV-0084", "QUARANTINED", ("rule26g-link:OBL-017",
                                                             "rule26g-link:EXM-009", "rule26g-retained-quantity")),
    "ecommerce-filter-initial": ("PROV-0092", "DISPUTED", ("open-question:UQ-002",)),
    "ecommerce-filter-substituted": ("PROV-0094", "DISPUTED", ("open-question:UQ-002",)),
    "registry-2026": ("PROV-0161", "QUARANTINED", ("gsr418-date-conflict",)),
    "retail-manufacture-amendment": ("PROV-0099", "QUARANTINED", ("manufacture-date-versions",)),
    "fast-food-restaurant": ("PROV-0057", "DISPUTED", ("open-question:UQ-005",)),
}
CLAUSE_LABELS = {
    "PROV-0142": "Rule 4 - Amendments to Rule 6 (FSSAI, COO, Best Before/Use By, MRP, Barcode/QR, E-commerce)",
    "PROV-0027": "Rule 6(1)(b)",
}


def store():
    default = Path.home() / "Library/Application Support/ComplianceSahayak/legal-sources"
    return LegalSourceStore(Path(os.environ.get("COMPLIANCESAHAYAK_LEGAL_SOURCE_STORE", default)))


def reject(detail="CORPUS_INTEGRITY_FAILURE", status=409):
    raise HTTPException(status, detail)


def public(value):
    """Strip internal locators while preserving member paths relative to the package."""
    if isinstance(value, dict):
        return {key: public(item) for key, item in value.items()
                if key not in {"repository_path", "original_path", "storage_path", "path"}
                or (key == "path" and isinstance(item, str) and item.startswith("extracted_text/"))}
    if isinstance(value, list):
        return [public(item) for item in value]
    return value


def eligible(row):
    manifest = row["manifest"]
    validation = row["validation"]
    if not (
        isinstance(manifest, dict) and isinstance(validation, dict)
        and row["activation_supported"] is False and row["classification"] == "RESEARCH_CANDIDATE"
        and row["format"] == FORMAT and manifest.get("format") == FORMAT
        and manifest.get("classification") == "RESEARCH_CANDIDATE" and manifest.get("activation_supported") is False
        and validation.get("status") == "VALIDATED_WITH_QUARANTINE"
        and validation.get("zip_matches_extracted") is True
        and validation.get("executable_predicates") == validation.get("qualified_legal_approvals") == 0
    ):
        reject("CORPUS_RELEASE_UNAVAILABLE")
    body = {key: value for key, value in manifest.items() if key != "release_sha256"}
    if sha256(canonical(body)).hexdigest() != row["sha256"] or manifest.get("release_sha256") != row["sha256"]:
        reject()


def summary(row, projections):
    return {"release_id": str(row["id"]), "sha256": row["sha256"], "format": row["format"],
            "classification": row["classification"], "activation_supported": False,
            "imported_at": row["imported_at"], "validation_status": row["validation"]["status"],
            "counts": row["validation"]["record_counts"],
            "record_counts": dict(Counter(record["kind"] for record in projections[corpus.record])),
            "qualified_legal_approval": "PENDING",
            "qualified_legal_approvals": row["validation"]["qualified_legal_approvals"],
            "executable_predicates": 0}


async def get_release(db, release_id, digest=None):
    row = (await db.execute(select(corpus.release).where(corpus.release.c.id == release_id))).mappings().one_or_none()
    if row is None:
        reject("CORPUS_RELEASE_NOT_FOUND", 404)
    if digest is not None and digest != row["sha256"]:
        reject("CORPUS_RELEASE_DIGEST_MISMATCH")
    eligible(row)
    return row


def read_members(hashes):
    backend = store()
    return {path: backend.read(checksum) for path, checksum in hashes.items()}


def digest_base64(digest):
    return b64encode(bytes.fromhex(digest)).decode("ascii")


def record_view(release_id, row, projections):
    kind, ident = row["kind"], row["record_id"]
    links = [edge for edge in projections[corpus.edge]
             if (edge["from_kind"], edge["from_id"]) == (kind, ident)
             or (edge["to_kind"], edge["to_id"]) == (kind, ident)]
    memberships = {member["path"]: member["sha256"] for member in projections[corpus.member]}
    artifacts = [{"role": item["role"], "sha256": memberships[item["artifact_path"]]}
                 for item in projections[corpus.record_artifact]
                 if (item["record_kind"], item["record_id"]) == (kind, ident)]
    return {"release_id": str(release_id), **public(row), "relationships": links,
            "artifacts": artifacts}


async def verified_release(db, release_id, digest=None):
    row = await get_release(db, release_id, digest)
    manifest = row["manifest"]
    try:
        expected = {f"package/{p}": h for p, h in manifest["package_member_sha256"].items()}
        expected.update({f"release/{p}": h for p, h in manifest["output_sha256"].items()})
        expected.update({f"supplemental/{s['repository_path']}": s["sha256"] for s in manifest["supplemental_sources"]})
        expected["release/release_manifest.json"] = sha256(canonical(manifest)).hexdigest()
        members = dict((await db.execute(select(corpus.member.c.path, corpus.member.c.sha256)
                                         .where(corpus.member.c.release_id == release_id))).all())
        if members != expected:
            reject("CORPUS_RELEASE_INCOMPLETE")
        # Read each unique artifact once, even when package and release paths share bytes.
        objects = await run_in_threadpool(read_members, {h: h for h in set(members.values())})
        sizes = dict((await db.execute(select(corpus.artifact.c.sha256, corpus.artifact.c.byte_count)
                                       .where(corpus.artifact.c.sha256.in_(objects)))).all())
        if sizes != {checksum: len(content) for checksum, content in objects.items()}:
            reject()
        grouped = defaultdict(dict)
        for path, checksum in members.items():
            namespace, _, relative = path.partition("/")
            grouped[namespace][relative] = objects[checksum]
        original_release, _, projections, _ = materialize(manifest, grouped["release"], grouped["package"],
                                                           grouped["supplemental"])
        if any(row[key] != original_release[key] for key in ("id", "package_sha256", "validation")):
            reject()
        for table in (corpus.record, corpus.edge, corpus.record_artifact):
            columns = [column for column in table.c if column.name != "release_id"]
            persisted = (await db.execute(select(*columns).where(table.c.release_id == release_id))).mappings()
            if sorted(canonical(dict(item)) for item in persisted) != sorted(canonical(item) for item in projections[table]):
                reject("CORPUS_RELEASE_INCOMPLETE")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise HTTPException(409, "CORPUS_INTEGRITY_FAILURE") from error
    return row, projections


def provenance(row, projections, findings):
    records = {(r["kind"], r["record_id"]): r for r in projections[corpus.record]}
    questions_by_provision = defaultdict(set)
    for edge in projections[corpus.edge]:
        if edge["relation"] == "QUESTION_ABOUT" and edge["to_kind"] == "provision":
            questions_by_provision[edge["to_id"]].add(edge["from_id"])
    referenced = {}
    for finding in findings:
        key = finding["id"]
        target, status, issues = REVIEW_LINKS.get(key, (SUPPORTED.get(key), "SUPPORTED", ()))
        provision = records.get(("provision", target))
        citation = finding["citation"]
        source = records.get(("source", provision["normalized"]["source_id"])) if provision else None
        if (source is None or citation.get("source_sha256") != source["original"]["sha256"]
                or citation.get("pdf_page") not in provision["normalized"]["pdf_page_indices"]
                or (status == "SUPPORTED" and provision["original"]["exact_provision_identifier"] != CLAUSE_LABELS[target])):
            status = "UNRESOLVED"
            target = None
        elif target:
            referenced[target] = {"provision_id": target, "source_id": source["record_id"],
                                  "source_sha256": source["original"]["sha256"],
                                  "pdf_pages": provision["normalized"]["pdf_page_indices"],
                                  "clause": provision["original"]["exact_provision_identifier"]}
        finding["research_mapping"] = {"status": status, "provision_id": target, "quarantine_ids": list(issues),
                                       "open_question_ids": sorted(questions_by_provision[target] | {
                                           issue.removeprefix("open-question:") for issue in issues
                                           if issue.startswith("open-question:")}),
                                       "qualified_legal_approval": "PENDING"}
        finding["finding_origin"] = "EXISTING_BOUNDED_CANDIDATE" if finding.get("expected_facts") else "EXISTING_REVIEW_CATALOGUE"
        finding["technical_state"] = finding["state"]
        if status != "SUPPORTED":
            finding["state"] = "LEGAL_INTERPRETATION_UNRESOLVED"
        finding["decision_grade"] = False
    return {"release_id": str(row["id"]), "sha256": row["sha256"], "classification": row["classification"],
            "open_question_ids": sorted(key for kind, key in records if kind == "question"),
            "quarantine_ids": sorted(key for kind, key in records if kind == "quarantine"),
            "referenced_provisions": list(referenced.values()),
            "qualification_status": "PENDING", "imported_predicates_executed": 0}
