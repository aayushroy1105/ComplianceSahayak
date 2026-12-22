"""Generate and score five deterministic variants of a synthetic package label.

Run recognition with the OCR service's Python and score with the AI service's
Python. Baseline captures should use the same model cache and fixture.
"""
import argparse
import json
from pathlib import Path
import re
import sys
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
SERVICE = ROOT / "services/ai-ocr"
FIXTURE = ROOT / "tests/fixtures/ocr/labels.json"


def recognize(truth, mode):
    import cv2
    import numpy as np

    sys.path.insert(0, str(SERVICE / "ocr_service"))
    from ocr_api.paddle_engine import OCREngine

    image = np.full((370, 760, 3), 246, np.uint8)
    for row, line in enumerate(truth["transcript"]):
        cv2.putText(image, line, (20, 38 + 37 * row), cv2.FONT_HERSHEY_SIMPLEX,
                    .74, (40, 40, 40), 1, cv2.LINE_AA)
    small = cv2.resize(image, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
    height, width = image.shape[:2]
    transform = cv2.getRotationMatrix2D((width / 2, height / 2), 7, 1)
    cases = {
        "clean": image,
        "small": small,
        "faint": cv2.convertScaleAbs(small, alpha=.43, beta=124),
        "rotated": cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE),
        "skew": cv2.warpAffine(image, transform, (width, height), borderValue=(246, 246, 246)),
    }
    engine = OCREngine()
    engine.initialize()
    engine.enhanced = mode != "legacy"
    results = {}
    for case, pixels in cases.items():
        if mode == "upscaled" and max(pixels.shape[:2]) < 500:
            pixels = cv2.resize(pixels, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        results[case] = engine.extract_text_detailed(cv2.imencode(".png", pixels)[1].tobytes())
    return results


def distance(expected, observed):
    previous = list(range(len(observed) + 1))
    for i, value in enumerate(expected, 1):
        current = [i]
        for j, item in enumerate(observed, 1):
            current.append(min(previous[j] + 1, current[-1] + 1, previous[j - 1] + (value != item)))
        previous = current
    return previous[-1]


def normalize(value):
    text = re.sub(r"\s+", " ", str(value).lower()).strip()
    return text[:-2] if re.fullmatch(r"\d+\.0", text) else text


def score(truth, cases):
    sys.path.insert(0, str(SERVICE / "ai"))
    from services.extraction.extractor import DeclarationExtractor

    transcript = normalize(" ".join(truth["transcript"]))
    fields = {**truth["fields"], "CONSUMER_CARE": "support@example.test"}
    records = []
    for case, result in cases.items():
        def order(block):
            x0, y0, x1, _ = block["bbox"]
            return (-x1, y0) if case == "rotated" else (round(y0 / 10), x0)

        blocks = sorted(result["blocks"], key=order)
        text = normalize(" ".join(block["text"] for block in blocks))
        declarations = {d.field_name: d for d in DeclarationExtractor().extract(blocks)}
        predictions = []
        for key, expected in fields.items():
            entry = declarations.get(key)
            found = bool(entry and entry.extraction_status == "FOUND")
            value = entry.normalized_value if found else None
            correct = found and normalize(value) == normalize(expected)
            predictions.append({"field": key, "found": found, "exact": correct,
                                "confidence": entry.confidence if found else None})
        records.append({"case": case, "cer": distance(transcript, text) / len(transcript),
                        "wer": distance(transcript.split(), text.split()) / len(transcript.split()),
                        "milliseconds": result["processing_time_ms"], "predictions": predictions})

    entries = [entry for record in records for entry in record["predictions"]]
    emitted = [entry for entry in entries if entry["found"]]
    dates = [entry for entry in entries if entry["field"].endswith("_DATE")]
    return {
        "cer": mean(r["cer"] for r in records), "wer": mean(r["wer"] for r in records),
        "field_exact_match": mean(x["exact"] for x in entries),
        "field_detection_recall": mean(x["found"] for x in entries),
        "date_exact_match": mean(x["exact"] for x in dates),
        "wrong_emission_rate": mean(not x["exact"] for x in emitted) if emitted else None,
        "emitted_mean_confidence": mean(x["confidence"] for x in emitted) if emitted else None,
        "emitted_brier": mean((x["confidence"] - x["exact"]) ** 2 for x in emitted) if emitted else None,
        "mean_milliseconds": mean(r["milliseconds"] for r in records), "cases": records,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["legacy", "current", "upscaled"], default="current")
    parser.add_argument("--score", type=Path, metavar="CAPTURE")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    truth = json.loads(FIXTURE.read_text())
    result = score(truth, json.loads(args.score.read_text())) if args.score else recognize(truth, args.mode)
    args.output.write_text(json.dumps(result, indent=2, default=lambda x: x.item()) + "\n")


if __name__ == "__main__":
    main()
