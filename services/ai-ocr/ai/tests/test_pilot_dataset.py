import pytest

from tools.pilot_dataset import audit_dataset


def test_zero_real_denominator_is_explicit(tmp_path):
    result = audit_dataset({"packages": []}, tmp_path)
    assert result["real_world_status"] == "NOT_ESTIMATED"
    assert result["holdout_packages"] == 0


def test_rejects_incomplete_pilot_provenance(tmp_path):
    with pytest.raises(ValueError, match="Invalid pilot package"):
        audit_dataset({"packages": [{"id": "pkg-000000000001"}]}, tmp_path)


def test_private_artifacts_and_aggregate_fixture_export(tmp_path):
    from hashlib import sha256
    import json

    from PIL import Image
    from tools.pilot_dataset import benchmark
    from tools.score_independent_holdout import FIELDS

    def pinned(path):
        return {"path": path.name, "sha256": sha256(path.read_bytes()).hexdigest()}

    def save(name, content):
        path = tmp_path / name
        path.write_text(json.dumps(content))
        return pinned(path)

    photo = tmp_path / "test.png"
    Image.new("RGB", (16, 16)).save(photo)
    fields = {key: {"visibility": "OUT_OF_FRAME"} for key in FIELDS}
    fields["PRODUCT_NAME"] = {"visibility": "READABLE", "value": "Fixture product",
                              "panel": "front", "box": [0, 0, 1, 1]}
    annotations = []
    for number in (1, 2):
        annotation = {"id": f"rev-{number:012x}", "blind": True, "origin": "HUMAN_INDEPENDENT",
                      "fields": fields}
        annotations.append({**annotation, "artifact": save(f"label{number}.json", annotation)})
    adjudication = {"adjudicator": "rev-000000000003", "adjudication_record": "fixture adjudication",
                   "fields": fields, "readable_transcripts": {"front": "Fixture product"}}
    package = {
        "id": "pkg-000000000001", "design_group": "grp-000000000001",
        "product_id": "prd-000000000001", "packaging_id": "pac-000000000001",
        "split": "holdout", "capture_kind": "SYNTHETIC_FIXTURE",
        "permission_record": {"reference": "perm-000000000001", "evaluation_allowed": True,
                              "aggregate_export_allowed": True, "valid_from": "2025-01-01",
                              "valid_through": "2025-12-31"},
        "images": {"front": {**pinned(photo), "sample_id": "img-000000000001", "visibility": "READABLE",
                             "surface": "front", "angle_degrees": 0, "captured_on": "2025-05-01"}},
        "review": {**adjudication, "annotators": annotations,
                   "adjudication_artifact": save("decision.json", adjudication)},
    }
    manifest = {"packages": [package]}
    assert audit_dataset(manifest, tmp_path)["independent_real_packages"] == 0
    pin = "a" * 64
    predictions = {"config_sha256": "b" * 64, "manifest_sha256": pin, "packages": {package["id"]: {
        "image_sha256": {"front": pinned(photo)["sha256"]}, "transcripts": {"front": "Fixture product"},
        "fields": {"PRODUCT_NAME": {"extraction_status": "FOUND", "normalized_value": "Fixture product",
                                    "box": [0, 0, 1, 1], "panel": "front", "confidence": 0.9}},
    }}}
    with pytest.raises(ValueError, match="zero eligible"):
        benchmark(manifest, predictions, pin)
    result = benchmark(manifest, predictions, pin, fixture=True)
    assert result["scoring_mode"] == "FIXTURE" and result["fields"]["PRODUCT_NAME"]["exact"] == 1
    assert "Fixture product" not in json.dumps(result) and package["id"] not in json.dumps(result)
    (tmp_path / "label1.json").write_text("{}")
    with pytest.raises(ValueError, match="digest"):
        audit_dataset(manifest, tmp_path)
