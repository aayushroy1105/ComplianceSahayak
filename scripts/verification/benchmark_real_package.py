"""Evaluate the photographed foil crop without miscounting out-of-frame fields.

With the OCR venv use --capture. With the AI venv use --score CAPTURE.json.
This is a known regression, not an independent evaluation set.
"""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

from benchmark_package_ocr import distance

ROOT = Path(__file__).resolve().parents[2]
LABEL = ROOT / "tests/fixtures/ocr/foil-crop-label.json"


def capture(base, enhanced):
    sys.path.insert(0, str(ROOT / "services/ai-ocr/ocr_service"))
    from ocr_api.paddle_engine import OCREngine

    engine = OCREngine()
    engine.initialize()
    engine.enhanced = enhanced
    return engine.extract_text_detailed(base)


def normalize(text):
    return " ".join(text.lower().split())


def same_value(field, value, target):
    if field in {"NET_QUANTITY", "MRP"}:
        return value is not None and math.isclose(float(value), float(target))
    return value == target


def score(labels, capture_result):
    sys.path.insert(0, str(ROOT / "services/ai-ocr/ai"))
    from services.extraction.extractor import DeclarationExtractor

    blocks = sorted(capture_result["blocks"], key=lambda block: (round(block["bbox"][1] / 90), block["bbox"][0]))
    expected = normalize(labels["transcript"])
    actual = normalize(" ".join(block["text"] for block in blocks))
    extracted = {d.field_name: d for d in DeclarationExtractor().extract(blocks)}
    rows = []
    for name, label in labels["fields"].items():
        entry = extracted.get(name)
        found = bool(entry and entry.extraction_status == "FOUND")
        visible = label["visibility"] == "visible"
        value = entry.normalized_value if found else None
        unit = entry.normalized_unit if found else None
        unit_matches = "unit" not in label or str(unit).lower().rstrip("s") == label["unit"].lower().rstrip("s")
        exact = found and visible and unit_matches and same_value(name, value, label["value"])
        rows.append({"field": name, "visibility": label["visibility"], "found": found, "exact": exact,
                     "value": value, "unit": unit, "confidence": entry.confidence if found else None})
    visible = [row for row in rows if row["visibility"] == "visible"]
    out_of_frame = [row for row in rows if row["visibility"] == "outside_crop"]
    return {
        "cer": distance(expected, actual) / len(expected),
        "wer": distance(expected.split(), actual.split()) / len(expected.split()),
        "visible_field_exact": sum(row["exact"] for row in visible),
        "visible_fields": len(visible),
        "visible_field_recall": sum(row["found"] for row in visible) / len(visible),
        "unsupported_out_of_frame_extractions": sum(row["found"] for row in out_of_frame),
        "out_of_frame_fields": len(out_of_frame),
        "processing_time_ms": capture_result["processing_time_ms"],
        "fields": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture", choices=["legacy", "enhanced"])
    mode.add_argument("--score", type=Path)
    args = parser.parse_args()
    labels = json.loads(LABEL.read_text())
    image = (ROOT / labels["image"]).read_bytes()
    if sha256(image).hexdigest() != labels["sha256"]:
        raise SystemExit("Photo differs from annotated source")
    result = (capture(image, args.capture == "enhanced") if args.capture
              else score(labels, json.loads(args.score.read_text())))
    print(json.dumps(result, indent=2, default=lambda value: value.item()))


if __name__ == "__main__":
    main()
