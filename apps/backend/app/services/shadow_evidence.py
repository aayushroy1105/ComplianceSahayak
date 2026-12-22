"""Read current dossier evidence without promoting observations to verified legal facts."""
from hashlib import sha256
import os
from pathlib import Path
import stat

from app.core.config import settings


DECLARATION_FIELDS = {
    1: "MANUFACTURER", 2: "MANUFACTURER", 3: "PRODUCT_NAME", 4: "PRODUCT_NAME",
    5: "NET_QUANTITY", 7: "MRP", 8: "MRP", 9: "MRP", 10: "MANUFACTURING_DATE",
    11: "MANUFACTURING_DATE", 12: "EXPIRY_DATE", 13: "COUNTRY_OF_ORIGIN",
    16: "CONSUMER_CARE", 17: "CONSUMER_CARE", 20: "MANUFACTURER", 21: "PRODUCT_NAME",
    22: "NET_QUANTITY", 27: "MANUFACTURER", 28: "CONSUMER_CARE", 30: "MANUFACTURER",
    31: "CONSUMER_CARE", 32: "MRP", 33: "NET_QUANTITY",
}
MAX_SOURCES = 32


def _verified_image(image, max_bytes):
    if not image.checksum:
        return "MISSING_SOURCE_DIGEST"
    path = Path(image.storage_path)
    if not path.is_absolute():
        path = Path(settings.ABSOLUTE_UPLOAD_DIR) / path.name
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                return "SOURCE_UNAVAILABLE"
            if info.st_size > max_bytes:
                return "SOURCE_TOO_LARGE"
            content = stream.read(max_bytes + 1)
            if len(content) > max_bytes:
                return "SOURCE_TOO_LARGE"
    except OSError:
        return "SOURCE_UNAVAILABLE"
    return ("BYTES_VERIFIED" if len(content) == image.file_size and sha256(content).hexdigest() == image.checksum
            else "SOURCE_INTEGRITY_FAILURE")


def inspect_dossier_evidence(dossier, revision, candidate_id, *, max_bytes):
    images = sorted(dossier.active_images, key=lambda image: (image.uploaded_at, str(image.id)))
    sources = [{
        "image_id": image.id, "source_sha256": image.checksum, "surface_hint": image.image_type,
        "uploaded_at": image.uploaded_at, "uploader_id": image.uploaded_by,
        "state": _verified_image(image, max_bytes),
    } for image in images[:MAX_SOURCES]]
    intact = {str(source["image_id"]): source for source in sources if source["state"] == "BYTES_VERIFIED"}
    key = DECLARATION_FIELDS.get(int(candidate_id.removeprefix("P6-DUTY-"))) if (
        candidate_id.startswith("P6-DUTY-") and candidate_id.removeprefix("P6-DUTY-").isdigit()) else None
    data = revision.data if revision else {}
    extraction = data.get("ocr", {})
    current = (extraction.get("evidence_revision") == dossier.evidence_revision
               and set(extraction.get("image_ids", ())) == {str(image.id) for image in images})
    ocr = []
    if key and current:
        for item in extraction.get("declarations", ()):
            source = intact.get(item.get("source_image_id"))
            value = item.get("raw_value") or item.get("normalized_value")
            if item["field_name"] == key and source and value is not None:
                if item.get("extraction_status") not in {"FOUND", "UNCERTAIN", "CONFLICTING"}:
                    continue
                ocr.append({
                    "key": key, "value": value, "extraction_status": item["extraction_status"],
                    "image_id": source["image_id"], "source_sha256": source["source_sha256"],
                    "surface_hint": source["surface_hint"], "confidence": item.get("confidence"),
                    "bounding_box": item.get("bounding_box"),
                    "assurance": "CURRENT_SOURCE_BYTES_VERIFIED_EXTRACTION_INPUT_DIGEST_UNRECORDED",
                })
    value = data.get("overrides", {}).get(key)
    manual = [] if value is None or value == "" else [{
        "key": key, "value": value, "source_sha256": None,
        "assurance": "RECORDED_OFFICER_VALUE_NO_ORIGINAL_IMAGE_BINDING",
    }]
    comparisons = []
    if manual:
        for item in ocr:
            if isinstance(item["value"], str) and isinstance(value, str) and item["extraction_status"] == "FOUND":
                same = " ".join(item["value"].casefold().split()) == " ".join(value.casefold().split())
                comparisons.append({"key": key, "image_id": item["image_id"],
                                    "state": "MATCHING_OBSERVATION" if same else "CONTRADICTORY_OBSERVATION",
                                    "comparison": "literal_text_case_and_whitespace_normalized"})
    return {
        "binding": {
            "dossier_id": dossier.id, "product_id": dossier.product_id or dossier.id, "package_id": dossier.id,
            "evidence_revision": dossier.evidence_revision, "declaration_revision_id": revision.id if revision else None,
            "declaration_revision": revision.number if revision else None,
            "revision_recorded_at": revision.created_at if revision else None,
            "revision_actor_id": revision.actor_id if revision else None,
        },
        "sources": sources, "source_limit_reached": len(images) > MAX_SOURCES,
        "ocr_state": "CURRENT_DECLARATION_SNAPSHOT" if current else "MISSING_OR_STALE_OCR",
        "ocr": ocr, "officer": manual, "comparisons": comparisons,
    }
