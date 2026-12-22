"""Run a labelled image evaluation against an existing AI extraction endpoint."""
import argparse
from collections import Counter, defaultdict
import io
import json
from pathlib import Path
import re
import statistics

import httpx
from PIL import Image, ImageDraw, ImageFont

FIELDS = ("MANUFACTURER", "IMPORTER", "PRODUCT_NAME", "NET_QUANTITY", "MRP",
          "MANUFACTURING_DATE", "EXPIRY_DATE", "COUNTRY_OF_ORIGIN", "CONSUMER_CARE")


def annotation(value, panel, box):
    return {"value": value, "panel": panel, "box": box}


def make_panel(lines, *, foreground="black", background="white"):
    image = Image.new("RGB", (1440, 960), background)
    canvas = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=44)
    text_lines = []
    fields = {}
    for index, (line, field, expected) in enumerate(lines):
        y = 60 + 120 * index
        canvas.text((80, y), line, font=font, fill=foreground)
        left, top, right, bottom = canvas.textbbox((80, y), line, font=font)
        box = [left - 12, top - 12, right + 12, bottom + 12]
        text_lines.append({"text": line, "box": box})
        if field:
            fields[field] = {"value": expected, "box": box}
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=92)
    return buffer.getvalue(), text_lines, fields


def international_fixture():
    front, front_lines, front_fields = make_panel([
        ("MINT TOOTHPASTE", "PRODUCT_NAME", "MINT TOOTHPASTE"),
        ("Net Quantity: 0.10 kg", "NET_QUANTITY", [100, "g"]),
        ("MRP INR 120.00", "MRP", [120, "INR"]),
        ("Country of Origin: France", "COUNTRY_OF_ORIGIN", "France"),
        ("Dentifrice a la menthe", None, None),
    ])
    back, back_lines, back_fields = make_panel([
        ("Manufactured by: Alpine Laboratories Ltd., Paris", "MANUFACTURER", "Alpine Laboratories Ltd."),
        ("Packed by: Mont Packaging Ltd., Paris", None, None),
        ("Imported by: Harbour Imports Pvt. Ltd., Mumbai", "IMPORTER", "Harbour Imports Pvt. Ltd."),
        ("Mfg Date: 03/2026", "MANUFACTURING_DATE", "2026-03"),
        ("Expiry Date: 03/2028", "EXPIRY_DATE", "2028-03"),
        ("Consumer Care: 1800 123 4567", "CONSUMER_CARE", {"contains": "18001234567"}),
    ], foreground="#666666", background="#dddddd")
    fields = {name: {**field, "panel": panel} for panel, entries in (("front", front_fields), ("back", back_fields))
              for name, field in entries.items()}
    fields["NET_QUANTITY"]["printed"] = "0.10 kg"
    return {"id": "generated-international", "origin": "international", "real": False,
            "images": {"front": front, "back": back}, "lines": {"front": front_lines, "back": back_lines},
            "fields": fields, "category": "COSMETIC"}


def photographed_fixture(path):
    # The visible manufacture and price headings do not provide a reliable value.
    return {"id": "photographed-indian", "origin": "domestic", "real": True, "images": {"back": path.read_bytes()},
            "lines": {},
            "fields": {
                "PRODUCT_NAME": annotation("NAVRATTAN", "back", [326, 207, 610, 271]),
                "MANUFACTURER": annotation("Haldiram Snacks Pvt. Ltd.", "back", [452, 280, 639, 333]),
                "IMPORTER": None,
                "NET_QUANTITY": annotation([440, "g"], "back", [231, 625, 430, 660]),
                "COUNTRY_OF_ORIGIN": annotation("India", "back", [455, 343, 609, 374]),
                "CONSUMER_CARE": annotation("0120-2400286, SALES@HALDIRAM.COM", "back", [453, 397, 713, 566]),
                "EXPIRY_DATE": annotation("5 months", "back", [227, 744, 436, 774]),
            }, "category": "FOOD"}


def conflict_fixture():
    front, _, _ = make_panel([("MRP Rs. 120.00", None, None)])
    back, _, _ = make_panel([("MRP Rs. 140.00", None, None)])
    return {"id": "generated-price-conflict", "origin": "unspecified", "real": False,
            "images": {"front": front, "back": back}, "lines": {},
            "fields": {}, "conflict": "MRP"}


def normalized(text):
    return re.sub(r"\s+", " ", str(text).casefold()).strip()


def distance(left, right):
    row = list(range(len(right) + 1))
    for i, a in enumerate(left, 1):
        update = [i]
        for j, b in enumerate(right, 1):
            update.append(min(update[-1] + 1, row[j] + 1, row[j-1] + (a != b)))
        row = update
    return row[-1]


def in_region(box, region):
    if not box or len(box) != 4:
        return False
    x1, y1, x2, y2 = box
    left, top, right, bottom = region
    return x1 < x2 and y1 < y2 and left <= (x1 + x2) / 2 <= right and top <= (y1 + y2) / 2 <= bottom


def matches(expected, name, result):
    value = result.get("normalized_value")
    unit = result.get("normalized_unit")
    if isinstance(expected, list):
        if name == "NET_QUANTITY":
            comparison = (result.get("structured_value") or {}).get("comparison_quantity") or {}
            value, unit = comparison.get("value"), comparison.get("unit")
        return value == expected[0] and unit == expected[1]
    if isinstance(expected, dict):
        needle = re.sub(r"\W", "", expected["contains"].casefold())
        actual = re.sub(r"\W", "", normalized(value))
        return needle in actual
    return normalized(value).rstrip(".") == normalized(expected).rstrip(".")


def evaluate(fixtures, base_url):
    summaries = defaultdict(Counter)
    results = []
    with httpx.Client(timeout=240) as client:
        for fixture in fixtures:
            image_ids = {panel: f"{fixture['id']}-{panel}" for panel in fixture["images"]}
            response = client.post(base_url.rstrip("/") + "/ai/extract",
                                   data={"scan_id": fixture["id"], "image_ids": list(image_ids.values())},
                                   files=[("images", (f"{panel}.jpg", data, "image/jpeg"))
                                          for panel, data in fixture["images"].items()])
            response.raise_for_status()
            data = response.json()
            decls = {item["field_name"]: item for item in data["declarations"]}
            blocks = data.get("raw_ocr_blocks") or []
            item = {"id": fixture["id"], "origin": fixture["origin"], "real": fixture["real"],
                    "outcome": data.get("extraction_outcome"), "fields": {},
                    "category_expected": fixture.get("category"),
                    "category_actual": data["product"].get("product_category")}
            cohort = f"real_{fixture['origin']}" if fixture["real"] else "synthetic"
            quality = []
            for panel, lines in fixture["lines"].items():
                for line in lines:
                    text = normalized(line["text"])
                    regions = [normalized(b["text"]) for b in blocks
                               if b.get("source_image_id") == image_ids[panel] and in_region(b.get("bbox"), line["box"])]
                    error = min((distance(text, region) for region in regions), default=len(text))
                    quality.append(error / max(1, len(text)))
            item["annotated_line_error_rate"] = statistics.mean(quality) if quality else None
            for name, annotation_ in fixture["fields"].items():
                declaration = decls.get(name, {})
                present = declaration.get("extraction_status") == "FOUND"
                correct = not present if annotation_ is None else present and matches(annotation_["value"], name, declaration)
                counts = Counter(total=1, exact=int(correct), tp=int(correct and present),
                                 fp=int(present and not correct), fn=int(annotation_ is not None and not correct))
                result = {"actual": declaration.get("normalized_value"), "status": declaration.get("extraction_status"),
                          "confidence": declaration.get("confidence"), "exact": correct}
                if annotation_ is not None:
                    if "printed" in annotation_:
                        result["printed_quantity_exact"] = normalized(declaration.get("raw_value")) == normalized(annotation_["printed"])
                    bounds = annotation_["box"]
                    source = image_ids[annotation_["panel"]]
                    detected = any(b.get("source_image_id") == source and in_region(b.get("bbox"), bounds) for b in blocks)
                    result["ocr_box_in_expected_region"] = detected
                    if present:
                        counts["binding_checked"] = 1
                        counts["binding_correct"] = int(declaration.get("source_image_id") == source)
                        counts["box_correct"] = int(counts["binding_correct"] and in_region(declaration.get("bounding_box"), bounds))
                    if not correct:
                        result["failure"] = ("no_ocr_box_in_region" if not detected else
                                             "ocr_present_review_recognition_or_extraction" if not present else
                                             "wrong_extraction_or_normalization")
                item["fields"][name] = result
                for group in ("overall", cohort, name, f"{cohort}/{name}"):
                    summaries[group].update(counts)
            if fixture.get("conflict"):
                field = decls.get(fixture["conflict"], {})
                item["conflict_detected"] = field.get("extraction_status") == "CONFLICTING"
            results.append(item)
    def rate(n, d):
        return n / d if d else None
    metrics = {group: {**counts, "accuracy": rate(counts["exact"], counts["total"]),
                       "precision": rate(counts["tp"], counts["tp"] + counts["fp"]),
                       "recall": rate(counts["tp"], counts["tp"] + counts["fn"]),
                       "binding_rate": rate(counts["binding_correct"], counts["binding_checked"]),
                       "box_region_hit_rate": rate(counts["box_correct"], counts["binding_checked"])}
               for group, counts in summaries.items()}
    calibration = [(field["confidence"] - int(field["exact"])) ** 2 for row in results
                   for field in row["fields"].values() if field["status"] == "FOUND" and field["confidence"] is not None]
    return {"metrics": metrics, "fixtures": results,
            "cohort_counts": dict(Counter(f"real_{item['origin']}" if item["real"] else "synthetic" for item in results)),
            "confidence_brier_found_only": statistics.mean(calibration) if calibration else None,
            "confidence_samples": len(calibration)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8002")
    parser.add_argument("--domestic-photo", type=Path, help="Known 900x900 1310003997_Back.jpeg fixture")
    parser.add_argument("--manifest", type=Path, help="JSON array of annotated JPEG fixtures, with image paths relative to the manifest")
    args = parser.parse_args()
    fixtures = [international_fixture(), conflict_fixture()]
    if args.domestic_photo:
        fixtures.insert(0, photographed_fixture(args.domestic_photo))
    if args.manifest:
        for item in json.loads(args.manifest.read_text()):
            fixtures.append({
                **item,
                "images": {panel: (args.manifest.parent / path).read_bytes() for panel, path in item["images"].items()},
            })
    report = evaluate(fixtures, args.base_url)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
