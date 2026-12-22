"""Validate private Phase 11 evidence and export aggregate-only OCR results."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re

from PIL import Image

from tools.score_independent_holdout import frozen_manifest, matches, score, validate


def _opaque(value, prefix):
    return isinstance(value, str) and re.fullmatch(prefix + r"-[0-9a-f]{12}", value) is not None


def _artifact(root, reference):
    path = (root / reference["path"]).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError("Artifact must be a file inside the private dataset")
    payload = path.read_bytes()
    if sha256(payload).hexdigest() != reference["sha256"]:
        raise ValueError("Artifact digest mismatch")
    return payload


def audit_dataset(manifest, root):
    samples = set()
    for row in manifest["packages"]:
        if not all(_opaque(row.get(key), prefix) for key, prefix in (
            ("id", "pkg"), ("design_group", "grp"), ("product_id", "prd"), ("packaging_id", "pac"),
        )):
            raise ValueError("Invalid pilot package identity")
        if row.get("capture_kind") not in {"PERMISSIONED_REAL", "SYNTHETIC_FIXTURE"}:
            raise ValueError("Declare the capture kind")
        permission = row["permission_record"]
        if not (_opaque(permission.get("reference"), "perm") and permission.get("evaluation_allowed") is True
                and permission.get("aggregate_export_allowed") is True):
            raise ValueError("Explicit permission for evaluation and aggregate export is required")
        if row["capture_kind"] == "PERMISSIONED_REAL" and not _opaque(permission.get("verified_by"), "rev"):
            raise ValueError("Permission must name an independent custodian reference")
        for image in row["images"].values():
            sample = image.get("sample_id")
            if not _opaque(sample, "img") or sample in samples or image.get("visibility") not in {
                "READABLE", "PARTIAL", "UNREADABLE",
            } or not isinstance(image.get("surface"), str) or not image["surface"].strip() or not (
                type(image.get("angle_degrees")) in (int, float) and 0 <= image["angle_degrees"] < 360
            ):
                raise ValueError("Invalid pilot image metadata")
            samples.add(sample)
            captured = date.fromisoformat(image["captured_on"])
            if not date.fromisoformat(permission["valid_from"]) <= captured <= date.fromisoformat(permission["valid_through"]):
                raise ValueError("Capture outside permission interval")
            if row["capture_kind"] == "PERMISSIONED_REAL" and date.today() > date.fromisoformat(permission["valid_through"]):
                raise ValueError("Permission expired")
            payload = _artifact(root, image)
            with Image.open(BytesIO(payload)) as original:
                original.verify()
        if row["split"] != "holdout":
            continue
        review = row["review"]
        if row["capture_kind"] == "PERMISSIONED_REAL" and permission["verified_by"] in {
            review.get("adjudicator"), *(a["id"] for a in review["annotators"]),
        }:
            raise ValueError("Permission custodian must be distinct from reviewers")
        if not _opaque(review.get("adjudicator"), "rev"):
            raise ValueError("Adjudicator requires opaque identity")
        for annotation in review["annotators"]:
            if not _opaque(annotation.get("id"), "rev") or annotation.get("origin") != "HUMAN_INDEPENDENT":
                raise ValueError("References must be independently human-authored")
            retained = json.loads(_artifact(root, annotation["artifact"]))
            expected = {key: annotation[key] for key in ("id", "blind", "origin", "fields")}
            if retained != expected:
                raise ValueError("Original annotation differs from its pinned artifact")
        retained = json.loads(_artifact(root, review["adjudication_artifact"]))
        expected = {key: review[key] for key in ("adjudicator", "adjudication_record", "fields", "readable_transcripts")}
        if retained != expected:
            raise ValueError("Adjudication differs from its pinned artifact")
        if any(panel not in row["images"] or not isinstance(value, str) or not value
               for panel, value in review["readable_transcripts"].items()):
            raise ValueError("Transcript must identify a known image surface")

    validate(manifest, root)
    holdout = [p for p in manifest["packages"] if p["split"] == "holdout"]
    real = [p for p in holdout if p["capture_kind"] == "PERMISSIONED_REAL"]
    return {
        "holdout_packages": len(holdout), "independent_real_packages": len(real),
        "independent_real_groups": len({p["design_group"] for p in real}),
        "independent_real_images": sum(len(p["images"]) for p in real),
        "independent_real_fields": sum(len(p["review"]["fields"]) for p in real),
        "real_world_status": "AWAITING_PINNED_PREDICTIONS" if real else "NOT_ESTIMATED",
        "annotation_disagreements": sum(
            first != p["review"]["annotators"][1]["fields"][field]
            for p in holdout for field, first in p["review"]["annotators"][0]["fields"].items()
        ),
    }


def benchmark(manifest, predictions, manifest_digest, *, fixture=False):
    if predictions.get("manifest_sha256") != manifest_digest or not re.fullmatch(
        r"[0-9a-f]{64}", predictions.get("config_sha256", ""),
    ):
        raise ValueError("Predictions need the exact manifest and configuration pins")
    declared_kind = "SYNTHETIC_FIXTURE" if fixture else "PERMISSIONED_REAL"
    packages = [p for p in manifest["packages"] if p["split"] == "holdout"]
    if not packages or any(p["capture_kind"] != declared_kind for p in packages):
        raise ValueError("Holdout has zero eligible packages or mixes scoring modes")
    report = score(manifest, predictions)
    report["scoring_mode"] = "FIXTURE" if fixture else "PERMISSIONED_REAL"
    report["manifest_sha256"] = manifest_digest
    report["quality_denominators"] = {
        "adjudicated_visibility": dict(Counter(item["visibility"] for p in packages
                                              for item in p["review"]["fields"].values())),
        "unreadable_images": sum(i["visibility"] == "UNREADABLE" for p in packages for i in p["images"].values()),
        "partial_images": sum(i["visibility"] == "PARTIAL" for p in packages for i in p["images"].values()),
    }
    unreadable = Counter(ambiguous_slots=0, ambiguous_emissions=0)
    cohorts = {field: defaultdict(Counter) for field in ("product_id", "design_group")}
    for p in packages:
        fields = predictions["packages"][p["id"]]["fields"]
        for key, label in p["review"]["fields"].items():
            prediction = fields.get(key) or {}
            if label["visibility"] == "READABLE":
                for dimension, values in cohorts.items():
                    group = values[p[dimension]]
                    group["readable"] += 1
                    group["exact"] += (prediction.get("extraction_status") == "FOUND"
                                       and matches(label["value"], key, prediction))
            if label["visibility"] == "AMBIGUOUS":
                unreadable["ambiguous_slots"] += 1
                unreadable["ambiguous_emissions"] += (fields.get(key) or {}).get("extraction_status") == "FOUND"
    report["unreadable_observations"] = dict(unreadable)
    report["cohort_variation"] = {}
    for dimension, values in cohorts.items():
        rates = [group["exact"] / group["readable"] for group in values.values()]
        report["cohort_variation"][dimension] = {
            "cohorts_with_readable_fields": len(rates),
            "readable_fields": sum(group["readable"] for group in values.values()),
            "min_recall": min(rates) if len(rates) >= 2 else None,
            "max_recall": max(rates) if len(rates) >= 2 else None,
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--predictions-sha256")
    parser.add_argument("--fixture", action="store_true")
    args = parser.parse_args()
    try:
        manifest = frozen_manifest(args.manifest.read_bytes(), args.manifest_sha256)
        report = audit_dataset(manifest, args.manifest.parent)
        if args.predictions:
            predictions = frozen_manifest(args.predictions.read_bytes(), args.predictions_sha256)
            report.update(benchmark(manifest, predictions, args.manifest_sha256, fixture=args.fixture))
            report["prediction_sha256"] = args.predictions_sha256
            if not args.fixture:
                report["real_world_status"] = "ESTIMATED_FOR_THIS_HOLDOUT"
    except (KeyError, TypeError, ValueError, OSError) as error:
        # Avoid echoing paths, source text, or identity material from private inputs.
        parser.error(f"Dataset or prediction validation failed ({type(error).__name__})")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
