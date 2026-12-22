"""Verify Gazette originals and inventory coverage against page-numbered captures."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
INVENTORY = ROOT / "docs/legal/PHASE_10_SOURCE_INVENTORY.json"
CATALOGUE = ROOT / "apps/backend/app/legal/gazette_review.json"
TOPICS = {
    "scope": r"applicability|application of chapter|shall not apply|retail sale",
    "legal change": r"substitut|supersed|omit|corrigendum|amendment|insert",
    "commencement": r"come into force|with effect from|commencement",
    "declarations": r"declaration|country of origin|consumer complaints|net quantity",
    "exemption": r"exempt|proviso|provided that|provided further",
    "appendices": r"annexure|schedule|table\s+[\dIVX]+",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--originals", required=True, type=Path)
    parser.add_argument("--captures", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    sources = json.loads(INVENTORY.read_text())
    provisions = json.loads(CATALOGUE.read_text())
    originals = {p.relative_to(args.originals).as_posix(): p for p in args.originals.rglob("*")
                 if p.is_file() and p.suffix.lower() == ".pdf"}
    names = {row["file"] for row in sources}
    rows = []
    for source in sources:
        filename = source["file"]
        original = originals.get(filename)
        if original is None or sha256(original.read_bytes()).hexdigest() != source["sha256"]:
            raise SystemExit(f"Missing or changed original: {filename}")
        captures = json.loads((args.captures / f'{source["id"]}-pages.json').read_text())
        if [p["page"] for p in captures] != list(range(1, source["pages"] + 1)):
            raise SystemExit(f"Missing, duplicate, or reordered pages: {filename}")
        pdf_provisions = [p for p in provisions if p["source_document"] == filename]
        for provision in pdf_provisions:
            if provision["source_sha256"] != source["sha256"] or not 1 <= provision["pdf_page"] <= len(captures):
                raise SystemExit(f"Broken source reference: {provision['id']}")
        rows.append({**source, "pages_review": [{
            "page": page["page"], "capture_method": page["method"],
            "capture_available": bool(page.get("text", "").strip()),
            "discovery_topics": [topic for topic, pattern in TOPICS.items()
                                 if re.search(pattern, page.get("text", ""), re.I)],
            "candidate_citations": [p["id"] for p in pdf_provisions if p["pdf_page"] == page["page"]],
        } for page in captures]})
    extra = sorted(originals.keys() - names)
    args.output.write_text(json.dumps({"additional_pdfs": extra, "sources": rows}, indent=2, ensure_ascii=False) + "\n")
    if extra:
        raise SystemExit(f"Additional PDFs need ingestion: {extra}")
    missing = [(doc["file"], page["page"]) for doc in rows
               for page in doc["pages_review"] if not page["capture_available"]]
    if missing:
        raise SystemExit(f"Pages missing text: {missing}")
    print(f"Verified {len(rows)} original hashes and {sum(row['pages'] for row in rows)} numbered page captures")


if __name__ == "__main__":
    main()
