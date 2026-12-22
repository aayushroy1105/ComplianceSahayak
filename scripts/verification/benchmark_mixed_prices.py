"""Score hand-annotated mixed-price labels and optional synthetic OCR captures."""
import argparse
import importlib.util
import json
from pathlib import Path
from statistics import mean
import sys

from benchmark_package_ocr import distance
import time

ROOT = Path(__file__).resolve().parents[2]
PARSER = ROOT / "services/ai-ocr/ai/services/extraction/parsers/mrp_parser.py"


def capture(cases, mode):
    import cv2
    import numpy as np

    sys.path.insert(0, str(ROOT / "services/ai-ocr/ocr_service"))
    from ocr_api.paddle_engine import OCREngine

    engine = OCREngine()
    engine.initialize()
    engine.enhanced = mode == "enhanced"
    rows = []
    for index, case in enumerate(cases):
        pixels = np.full((200, 1120, 3), 242, np.uint8)
        cv2.putText(pixels, case["text"], (20, 105), cv2.FONT_HERSHEY_SIMPLEX,
                    .85, (36, 36, 36), 2, cv2.LINE_AA)
        condition = ["clean", "half-size", "faint", "rotated", "skewed", "mild blur"][index % 6]
        if condition == "half-size":
            pixels = cv2.resize(pixels, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
        elif condition == "faint":
            pixels = cv2.convertScaleAbs(pixels, alpha=.35, beta=150)
        elif condition == "rotated":
            pixels = cv2.rotate(pixels, cv2.ROTATE_90_CLOCKWISE)
        elif condition == "skewed":
            transform = cv2.getRotationMatrix2D((560, 100), 5, 1)
            pixels = cv2.warpAffine(pixels, transform, (1120, 200), borderValue=(242, 242, 242))
        elif condition == "mild blur":
            pixels = cv2.GaussianBlur(pixels, (3, 3), .7)
        result = engine.extract_text_detailed(cv2.imencode(".png", pixels)[1].tobytes())
        blocks = sorted(result["blocks"], key=lambda block: block["bbox"][1 if condition == "rotated" else 0])
        rows.append({**case, "condition": condition,
                     "recognized": " ".join(block["text"] for block in blocks),
                     "ocr_ms": result["processing_time_ms"]})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parser", type=Path, default=PARSER)
    parser.add_argument("--capture", choices=["legacy", "enhanced"])
    parser.add_argument("--ocr-input", type=Path)
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("price_benchmark_parser", args.parser)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cases = json.loads((ROOT / "tests/fixtures/ocr/mixed-price-labels.json").read_text())
    if args.capture:
        print(json.dumps(capture(cases, args.capture), indent=2))
        return
    if args.ocr_input:
        cases = json.loads(args.ocr_input.read_text())
    rows = []
    for case in cases:
        text = case.get("recognized", case["text"])
        started = time.perf_counter_ns()
        result = module.parse_mrp_detailed(text, text.lower())
        value = result["normalized_value"]
        rows.append({**case, "observed": value, "status": result["status"],
                     "runtime_us": (time.perf_counter_ns() - started) / 1e3})
    positives = [row for row in rows if row["mrp"] is not None]
    negatives = [row for row in rows if row["mrp"] is None]
    transcription = {}
    if args.ocr_input:
        text_pairs = [(row["text"].lower(), row["recognized"].lower()) for row in rows]
        transcription = {
            "cer": sum(distance(a, b) for a, b in text_pairs) / sum(len(a) for a, _ in text_pairs),
            "wer": sum(distance(a.split(), b.split()) for a, b in text_pairs) / sum(len(a.split()) for a, _ in text_pairs),
            "mean_ocr_ms": mean(row["ocr_ms"] for row in rows),
        }
    print(json.dumps({
        "cases": rows,
        **transcription,
        "exact_count": sum(row["mrp"] == row["observed"] for row in rows),
        "price_recall": sum(row["mrp"] == row["observed"] for row in positives) / len(positives),
        "false_positives": sum(row["observed"] is not None for row in negatives),
        "mean_runtime_us": mean(row["runtime_us"] for row in rows),
    }, indent=2))


if __name__ == "__main__":
    main()
