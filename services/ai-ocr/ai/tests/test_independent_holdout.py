from copy import deepcopy
from hashlib import sha256

import pytest

from tools.score_independent_holdout import FIELDS, score, validate


def test_independent_annotations_and_positive_denominator(tmp_path):
    image = tmp_path / "synthetic.jpg"
    image.write_bytes(b"synthetic fixture bytes")
    digest = sha256(image.read_bytes()).hexdigest()
    fields = {field: {"visibility": "OUT_OF_FRAME"} for field in FIELDS}
    fields["PRODUCT_NAME"] = {"visibility": "READABLE", "panel": "front",
                              "box": [0, 0, 1, 1], "value": "Synthetic tea"}
    package = {"id": "one", "split": "holdout", "design_group": "a", "permission_record": "synthetic",
               "images": {"front": {"path": image.name, "sha256": digest}},
               "review": {"annotators": [{"id": actor, "blind": True, "fields": fields} for actor in ("a", "b")],
                          "adjudicator": "c", "adjudication_record": "fixture",
                          "fields": fields, "readable_transcripts": {"front": "Synthetic tea"}}}
    manifest = {"packages": [package]}
    validate(manifest, tmp_path)
    predictions = {"config_sha256": "pinned", "packages": {"one": {
        "image_sha256": {"front": digest}, "transcripts": {"front": "Synthetic tea"},
        "fields": {"PRODUCT_NAME": {"extraction_status": "FOUND", "normalized_value": "Synthetic tea",
                                    "box": [0, 0, 1, 1], "panel": "front", "confidence": 0.9},
                   "IMPORTER": {"extraction_status": "FOUND", "normalized_value": "Text outside crop"}},
    }}}
    report = score(manifest, predictions, draws=5)
    assert report["recognition"]["cer"] == 0
    assert report["fields"]["PRODUCT_NAME"]["localized_hits"] == 1
    assert report["fields"]["IMPORTER"]["out_of_frame_emissions"] == 1
    assert report["fields"]["IMPORTER"]["precision"] is None

    invalid = deepcopy(package)
    invalid["review"]["fields"]["IMPORTER"]["visibility"] = "PACKAGE_ABSENT"
    with pytest.raises(ValueError, match="complete panels"):
        validate({"packages": [invalid]}, tmp_path)
    with pytest.raises(ValueError, match="crosses splits"):
        validate({"packages": [package, {**package, "id": "two", "split": "training"}]}, tmp_path)


def test_frozen_manifest_and_real_holdout_denominator():
    from tools.score_independent_holdout import frozen_manifest

    payload = b'{"packages":[]}'
    with pytest.raises(ValueError, match="digest"):
        frozen_manifest(payload, "0" * 64)
    assert frozen_manifest(payload, sha256(payload).hexdigest()) == {"packages": []}
    with pytest.raises(ValueError, match="zero packages"):
        score({"packages": []}, {"config_sha256": "0" * 64, "packages": {}})
