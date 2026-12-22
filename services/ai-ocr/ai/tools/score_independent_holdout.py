"""Validate independent package annotations and score pinned, saved predictions."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import re
from pathlib import Path
from random import Random

from tools.evaluate_images import FIELDS, distance, matches, normalized


VISIBILITY = {"READABLE", "AMBIGUOUS", "OUT_OF_FRAME", "SURFACE_ABSENT",
              "PACKAGE_ABSENT", "INAPPLICABLE", "UNKNOWN"}


def frozen_manifest(payload: bytes, expected_sha256: str):
    if sha256(payload).hexdigest() != expected_sha256:
        raise ValueError("Frozen manifest digest mismatch")
    return json.loads(payload)


def validate(manifest, root):
    groups = {}
    hashes = {}
    ids = set()
    for package in manifest["packages"]:
        identifier, group, split = (package[key] for key in ("id", "design_group", "split"))
        if identifier in ids or not group or split not in {"training", "validation", "holdout"}:
            raise ValueError("Invalid package, design group or split")
        ids.add(identifier)
        if groups.setdefault(group, split) != split:
            raise ValueError(f"Design group crosses splits: {group}")
        if not package["permission_record"] or not package["images"]:
            raise ValueError(f"Missing permission or images for {identifier}")
        for panel, image in package["images"].items():
            path = (root / image["path"]).resolve()
            if not path.is_relative_to(root.resolve()):
                raise ValueError(f"Image must be inside the dataset directory: {panel}")
            digest = sha256(path.read_bytes()).hexdigest()
            if image["sha256"] != digest or hashes.setdefault(digest, (identifier, panel)) != (identifier, panel):
                raise ValueError(f"Changed or duplicated image: {identifier}/{panel}")
        if split != "holdout":
            continue
        labels = package["review"]
        independent = labels["annotators"]
        if len(independent) != 2 or len({entry["id"] for entry in independent} | {labels["adjudicator"]}) != 3:
            raise ValueError(f"Two independent annotators and a separate adjudicator required: {identifier}")
        for entry in independent:
            if (not entry["id"] or entry["blind"] is not True or set(entry["fields"]) != set(FIELDS)
                    or any(field["visibility"] not in VISIBILITY for field in entry["fields"].values())):
                raise ValueError(f"Incomplete blind annotation: {identifier}")
        if not labels["adjudicator"] or not labels["adjudication_record"] or set(labels["fields"]) != set(FIELDS):
            raise ValueError(f"Incomplete adjudication: {identifier}")
        for fact in labels["fields"].values():
            if fact["visibility"] not in VISIBILITY:
                raise ValueError(f"Invalid field visibility: {identifier}")
            if fact["visibility"] == "PACKAGE_ABSENT" and package.get("complete_panels") is not True:
                raise ValueError(f"Package absence needs complete panels: {identifier}")
            if fact["visibility"] == "READABLE" and (fact.get("value") is None or fact["panel"] not in package["images"]):
                raise ValueError(f"Readable field needs a value and valid panel: {identifier}")
            if fact.get("box") is not None:
                left, top, right, bottom = fact["box"]
                if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
                    raise ValueError(f"Invalid normalized annotation box: {identifier}")


def overlap(left, right):
    if not right or len(right) != 4:
        return 0
    x1, y1, x2, y2 = left
    X1, Y1, X2, Y2 = right
    if not (0 <= X1 < X2 <= 1 and 0 <= Y1 < Y2 <= 1):
        return 0
    intersection = max(0, min(x2, X2) - max(x1, X1)) * max(0, min(y2, Y2) - max(y1, Y1))
    return intersection / ((x2 - x1) * (y2 - y1) + (X2 - X1) * (Y2 - Y1) - intersection)


def ratio(top, bottom):
    return top / bottom if bottom else None


def score(manifest, predictions, *, draws=1000):
    packages = [package for package in manifest["packages"] if package["split"] == "holdout"]
    if not packages:
        raise ValueError("Independent holdout contains zero packages")
    if set(predictions["packages"]) != {package["id"] for package in packages} or not predictions["config_sha256"]:
        raise ValueError("Predictions must cover the frozen holdout and identify the configuration")
    fields = defaultdict(Counter)
    grouped = defaultdict(lambda: defaultdict(Counter))
    calibration = defaultdict(list)
    recognition = Counter()
    for package in packages:
        run = predictions["packages"][package["id"]]
        if run["image_sha256"] != {panel: image["sha256"] for panel, image in package["images"].items()}:
            raise ValueError(f"Predictions reference a different image set: {package['id']}")
        if set(run["fields"]) - set(FIELDS):
            raise ValueError("Unexpected prediction field")
        for panel, reference in package["review"].get("readable_transcripts", {}).items():
            expected = normalized(reference)
            actual = normalized(run["transcripts"].get(panel, ""))
            recognition.update(chars=len(expected), char_errors=distance(expected, actual),
                               words=len(expected.split()), word_errors=distance(expected.split(), actual.split()))
        for field, label in package["review"]["fields"].items():
            result = run["fields"].get(field) or {}
            emitted = result.get("extraction_status") == "FOUND"
            visibility = label["visibility"]
            readable = visibility == "READABLE"
            negative = visibility == "PACKAGE_ABSENT"
            correct = readable and emitted and matches(label["value"], field, result)
            localized = readable and label.get("box") is not None
            metrics = Counter(positives=int(readable), exact=int(correct),
                              scorable_emissions=int(emitted and (readable or negative)),
                              abstentions=int(readable and not emitted), confirmed_negatives=int(negative),
                              false_negative_slot_emissions=int(negative and emitted),
                              out_of_frame=int(visibility == "OUT_OF_FRAME"),
                              out_of_frame_emissions=int(visibility == "OUT_OF_FRAME" and emitted),
                              localized=int(localized),
                              localized_hits=int(localized and correct and result.get("panel") == label["panel"]
                                                 and overlap(label["box"], result.get("box")) >= 0.5))
            fields[field].update(metrics)
            grouped[package["design_group"]][field].update(metrics)
            if emitted and (readable or negative) and (confidence := result.get("confidence")) is not None:
                if type(confidence) not in (int, float) or not 0 <= confidence <= 1:
                    raise ValueError("Invalid prediction confidence")
                calibration[field].append((confidence, correct))

    def interval(samples):
        valid = sorted(value for value in samples if value is not None)
        return [valid[int(p * (len(valid) - 1))] for p in (0.025, 0.975)] if valid and len(grouped) > 1 else None

    rng = Random(0)
    group_ids = list(grouped)
    field_results = {}
    for field, counts in fields.items():
        rates = [[], []]
        for _ in range(draws):
            summary = sum((grouped[group][field] for group in rng.choices(group_ids, k=len(group_ids))), Counter())
            rates[0].append(ratio(summary["exact"], summary["scorable_emissions"]))
            rates[1].append(ratio(summary["exact"], summary["positives"]))
        confidence = calibration[field]
        bins = [[(p, y) for p, y in confidence if min(int(p * 10), 9) == i] for i in range(10)]
        field_results[field] = {
            **counts, "false_positive_emissions": counts["scorable_emissions"] - counts["exact"],
            "false_negative_readable": counts["positives"] - counts["exact"], "precision": ratio(counts["exact"], counts["scorable_emissions"]),
            "recall": ratio(counts["exact"], counts["positives"]),
            "precision_95_ci": interval(rates[0]), "recall_95_ci": interval(rates[1]),
            "brier": ratio(sum((p - y) ** 2 for p, y in confidence), len(confidence)),
            "confidence_bins": [{"count": len(cohort), "mean_confidence": ratio(sum(p for p, _ in cohort), len(cohort)),
                                 "observed_accuracy": ratio(sum(y for _, y in cohort), len(cohort))} for cohort in bins],
        }
    return {"packages": len(packages), "design_groups": len(grouped), "config_sha256": predictions["config_sha256"],
            "recognition": {**recognition, "cer": ratio(recognition["char_errors"], recognition["chars"]),
                            "wer": ratio(recognition["word_errors"], recognition["words"])},
            "fields": field_results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--manifest-sha256", help="SHA-256 captured when adjudication was frozen")
    parser.add_argument("--fixture", action="store_true", help="Allow synthetic scoring, labelled fixture only")
    args = parser.parse_args()
    payload = args.manifest.read_bytes()
    if args.predictions and not args.manifest_sha256:
        parser.error("--predictions requires --manifest-sha256")
    manifest = frozen_manifest(payload, args.manifest_sha256) if args.manifest_sha256 else json.loads(payload)
    validate(manifest, args.manifest.parent)
    packages = [item for item in manifest["packages"] if item["split"] == "holdout"]
    report = {"validated_packages": len(manifest["packages"]), "holdout_packages": len(packages)}
    if args.predictions:
        prediction = json.loads(args.predictions.read_text())
        if not re.fullmatch(r"[0-9a-f]{64}", prediction.get("config_sha256", "")):
            parser.error("Predictions require a SHA-256 configuration pin")
        if prediction.get("manifest_sha256") != args.manifest_sha256:
            parser.error("Predictions must identify the frozen manifest")
        if not args.fixture and any(item.get("capture_kind") != "PERMISSIONED_REAL" for item in packages):
            parser.error("Real scoring requires PERMISSIONED_REAL capture provenance on every holdout package")
        report.update(score(manifest, prediction), scoring_mode="FIXTURE" if args.fixture else "PERMISSIONED_REAL")
    report["manifest_sha256"] = sha256(payload).hexdigest()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
