import io
import json
import os
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from api.routes import (
    _resolve_request_image_ids,
    restore_fallback_crop_bbox,
    scale_bbox_to_original_frame,
)
from core.config import settings
from core.vision import (
    ImageQualityMetrics,
    ImageQualityStatus,
    PreprocessingConfig,
    preprocess_image,
    validate_image,
)
from main import app
from schemas.rag import RetrievalMode, RetrievalResult, RetrievedChunk
from services.extraction.extractor import DeclarationExtractor


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _reset_mock_ai():
    old_mock = settings.MOCK_AI
    settings.MOCK_AI = False
    yield
    settings.MOCK_AI = old_mock


@pytest.fixture(autouse=True)
def _mock_quality():
    with patch("api.routes.assess_image_quality") as mock_assess:
        mock_assess.return_value = ImageQualityMetrics(
            blur_score=500.0,
            contrast=100.0,
            resolution_px=1920 * 1080,
            brightness=128.0,
            status=ImageQualityStatus.GOOD,
        )
        yield mock_assess


def _make_jpeg_bytes(size: tuple[int, int], orientation: int | None = None) -> bytes:
    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle([8, 8, size[0] - 8, size[1] - 8], outline="black", width=3)
    buf = io.BytesIO()
    if orientation is not None:
        exif = Image.Exif()
        exif[0x0112] = orientation
        img.save(buf, format="JPEG", exif=exif)
    else:
        img.save(buf, format="JPEG")
    buf.seek(0)
    return buf.read()


def _forward_right_crop_bbox(bbox: list[int], proc_w: int, proc_h: int) -> list[int]:
    """Forward-project a processed-image XYXY box into the right-edge 2x 90-CW crop frame."""
    x1, y1, x2, y2 = bbox
    crop_x = int(proc_w * 0.75)
    sx1, sy1, sx2, sy2 = (x1 - crop_x) * 2, y1 * 2, (x2 - crop_x) * 2, y2 * 2
    scaled_h = proc_h * 2
    # 90 deg CW (PIL ROTATE_270): (x, y) -> (H - y, x)
    rx1, rx2 = scaled_h - sy2, scaled_h - sy1
    ry1, ry2 = sx1, sx2
    return [rx1, ry1, rx2, ry2]


def _forward_left_crop_bbox(bbox: list[int], proc_w: int, proc_h: int) -> list[int]:
    """Forward-project a processed-image XYXY box into the left-edge 2x 90-CCW crop frame."""
    x1, y1, x2, y2 = bbox
    crop_w = int(proc_w * 0.25)
    scaled_w = crop_w * 2
    sx1, sy1, sx2, sy2 = x1 * 2, y1 * 2, x2 * 2, y2 * 2
    # 90 deg CCW (PIL ROTATE_90): (x, y) -> (y, W - x)
    lx1, lx2 = sy1, sy2
    ly1, ly2 = scaled_w - sx2, scaled_w - sx1
    return [lx1, ly1, lx2, ly2]


def test_restore_fallback_crop_bbox_right_and_left_exact_inverse():
    proc_w, proc_h = 1200, 900

    # Right edge box lies in x in [900, 1200]
    expected_right = [960, 120, 1020, 440]
    right_crop_box = _forward_right_crop_bbox(expected_right, proc_w, proc_h)
    restored_right = restore_fallback_crop_bbox(
        right_crop_box, side="right", proc_w=proc_w, proc_h=proc_h
    )
    assert restored_right == expected_right

    # Left edge box lies in x in [0, 300]
    expected_left = [60, 150, 120, 480]
    left_crop_box = _forward_left_crop_bbox(expected_left, proc_w, proc_h)
    restored_left = restore_fallback_crop_bbox(
        left_crop_box, side="left", proc_w=proc_w, proc_h=proc_h
    )
    assert restored_left == expected_left


def test_restore_fallback_crop_bbox_outward_rounding_and_clamping():
    proc_w, proc_h = 1000, 800
    # Crop width = 250 -> scaled_w = 500; odd rotated coordinates yield half-pixels after /2.0.
    # sy1 = 3 -> 1.5 (floor -> 1), sy2 = 101 -> 50.5 (ceil -> 51)
    # x1 = 497 -> sx2 = 3 -> 1.5, x2 = 505 -> partially outside crop_w=250 -> clamps at proc_w=1000
    restored = restore_fallback_crop_bbox(
        [1595.0, 495.0, 1605.0, 505.0],
        side="right",
        proc_w=proc_w,
        proc_h=proc_h,
    )
    assert restored is not None
    x1, y1, x2, y2 = restored
    assert 0 <= x1 < x2 <= proc_w
    assert 0 <= y1 < y2 <= proc_h

    # Completely out-of-bounds box is rejected rather than producing invalid coords
    oob = restore_fallback_crop_bbox([2000, 2000, 2100, 2100], side="left", proc_w=proc_w, proc_h=proc_h)
    assert oob is None


def test_scale_bbox_to_original_frame_over_1920():
    scaled = scale_bbox_to_original_frame(
        [100.3, 200.2, 500.6, 260.4],
        proc_w=1920,
        proc_h=1080,
        orig_w=3840,
        orig_h=2160,
    )
    # Exact 2.0 scale factor with outward rounding & clamping
    assert scaled == [200, 400, 1002, 521]


def test_preprocess_image_records_post_exif_original_dimensions(tmp_path):
    for orientation in (6, 8):
        in_path = os.path.join(tmp_path, f"raw_orient_{orientation}.jpg")
        out_path = os.path.join(tmp_path, f"proc_orient_{orientation}.jpg")
        # Stored raw size is portrait 2400x3200; EXIF 6/8 displays as landscape 3200x2400
        with open(in_path, "wb") as f:
            f.write(_make_jpeg_bytes((2400, 3200), orientation=orientation))

        val = validate_image(in_path)
        assert val.is_valid is True
        assert (val.width, val.height) == (3200, 2400)

        res = preprocess_image(
            in_path,
            out_path,
            PreprocessingConfig(max_dimension=1920, apply_contrast_enhancement=False),
        )
        assert res.success is True
        assert res.original_dimensions == [3200, 2400]
        assert res.processed_dimensions == [1920, 1440]
        assert "exif_transpose" in res.operations_applied


@patch("clients.ocr_client.OCRClient.extract_text", new_callable=AsyncMock)
@patch("services.rag.retriever.Retriever.retrieve")
def test_end_to_end_fallback_crops_and_primary_share_original_frame(
    mock_retrieve, mock_extract_text, client
):
    img_w, img_h = 1000, 800
    expected_right = [800, 120, 840, 360]
    expected_left = [60, 140, 100, 380]
    right_crop_box = _forward_right_crop_bbox(expected_right, img_w, img_h)
    left_crop_box = _forward_left_crop_bbox(expected_left, img_w, img_h)

    async def fake_ocr(image_path: str, image_id: str):
        if image_path.endswith("_right_rot.jpg"):
            return {
                "success": True,
                "image_id": image_id,
                "text_blocks": [
                    {"text": "MRP Rs. 150.00", "bbox": right_crop_box, "confidence": 0.94}
                ],
            }
        if image_path.endswith("_left_rot.jpg"):
            return {
                "success": True,
                "image_id": image_id,
                "text_blocks": [
                    {"text": "Exp Date: 12/2027", "bbox": left_crop_box, "confidence": 0.91}
                ],
            }
        # Primary OCR misses MRP and Date, triggering fallback crops
        return {
            "success": True,
            "image_id": image_id,
            "text_blocks": [
                {"text": "Net Quantity: 500 g", "bbox": [350, 100, 560, 140], "confidence": 0.98},
                {"text": "Mfd by: Acme Foods Pvt Ltd, India", "bbox": [350, 180, 680, 220], "confidence": 0.97},
                {"text": "Retail package", "bbox": [350, 250, 500, 280], "confidence": 0.99},
            ],
        }

    mock_extract_text.side_effect = fake_ocr
    mock_retrieve.return_value = RetrievalResult(
        query="q",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[
            RetrievedChunk(
                rule_id="LM-005",
                text="Every package shall bear MRP, Net Quantity, and Manufacturer.",
                score=0.95,
                source_document="Rules",
                source_section="Rule 6",
                corpus_hash="h",
                chunk_index=0,
            )
        ],
        corpus_hash="h",
    )

    resp = client.post(
        "/ai/analyze",
        data={
            "scan_id": "SCAN-FALLBACK",
            "metadata": json.dumps({"image_ids": ["11111111-1111-1111-1111-111111111111"]}),
        },
        files=[("images", ("pkg.jpg", _make_jpeg_bytes((img_w, img_h)), "image/jpeg"))],
    )
    assert resp.status_code == 200
    data = resp.json()

    blocks_by_text = {b["text"]: b for b in data["raw_ocr_blocks"]}
    assert blocks_by_text["Net Quantity: 500 g"]["bbox"] == [350, 100, 560, 140]
    assert blocks_by_text["MRP Rs. 150.00"]["bbox"] == expected_right
    assert blocks_by_text["MRP Rs. 150.00"]["confidence"] == 0.94
    assert blocks_by_text["Exp Date: 12/2027"]["bbox"] == expected_left
    assert blocks_by_text["Exp Date: 12/2027"]["confidence"] == 0.91

    decls = {d["field_name"]: d for d in data["declarations"]}
    assert decls["MRP"]["bounding_box"] == expected_right
    assert decls["MRP"]["source_image_id"] == "11111111-1111-1111-1111-111111111111"
    assert decls["EXPIRY_DATE"]["bounding_box"] == expected_left


@pytest.mark.parametrize("orientation", [None, 6, 8])
@patch("clients.ocr_client.OCRClient.extract_text", new_callable=AsyncMock)
@patch("services.rag.retriever.Retriever.retrieve")
def test_end_to_end_resized_and_exif_oriented_image_restores_original_coords(
    mock_retrieve, mock_extract_text, client, orientation
):
    # Without EXIF rotation, upload 3840x2160 -> processed 1920x1080 (scale 2.0)
    # With EXIF 6 or 8, store raw 2160x3840 -> display 3840x2160 -> processed 1920x1080 (scale 2.0)
    raw_size = (2160, 3840) if orientation in (6, 8) else (3840, 2160)
    img_bytes = _make_jpeg_bytes(raw_size, orientation=orientation)

    async def fake_ocr(image_path: str, image_id: str):
        # Verify OCR service receives the EXIF-transposed & downscaled 1920x1080 image
        if not image_path.endswith("_rot.jpg"):
            with Image.open(image_path) as sent_im:
                assert sent_im.size == (1920, 1080)
        return {
            "success": True,
            "image_id": image_id,
            "text_blocks": [
                {"text": "MRP Rs. 250.00", "bbox": [100, 200, 500, 260], "confidence": 0.99},
                {"text": "Net Quantity: 1 kg", "bbox": [100, 300, 420, 360], "confidence": 0.98},
                {"text": "Mfd by: Acme Foods", "bbox": [100, 400, 520, 460], "confidence": 0.97},
                {"text": "Exp Date: 11/2027", "bbox": [100, 500, 440, 560], "confidence": 0.96},
            ],
        }

    mock_extract_text.side_effect = fake_ocr
    mock_retrieve.return_value = RetrievalResult(
        query="q",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[
            RetrievedChunk(
                rule_id="LM-005",
                text="Requires MRP, Net Quantity, and Manufacturer.",
                score=0.95,
                source_document="Rules",
                source_section="Rule 6",
                corpus_hash="h",
                chunk_index=0,
            )
        ],
        corpus_hash="h",
    )

    resp = client.post(
        "/ai/analyze",
        data={"scan_id": f"SCAN-EXIF-{orientation or 1}"},
        files=[("images", ("large.jpg", img_bytes, "image/jpeg"))],
    )
    assert resp.status_code == 200
    data = resp.json()

    blocks_by_text = {b["text"]: b for b in data["raw_ocr_blocks"]}
    assert blocks_by_text["MRP Rs. 250.00"]["bbox"] == [200, 400, 1000, 520]
    assert blocks_by_text["Net Quantity: 1 kg"]["bbox"] == [200, 600, 840, 720]

    decls = {d["field_name"]: d for d in data["declarations"]}
    assert decls["MRP"]["bounding_box"] == [200, 400, 1000, 520]


def test_extractor_never_pairs_blocks_across_different_images():
    extractor = DeclarationExtractor()
    # Adjacent coordinates that pair on a single image, separated across two images:
    # "MRP" (img-1) + "250.00" (img-2) and "Mfg Date:" (img-1) + "05/2026" (img-2).
    cross_image_blocks = [
        {"text": "MRP", "bbox": [10, 10, 80, 40], "confidence": 0.95, "source_image_id": "img-1"},
        {"text": "250.00", "bbox": [10, 45, 130, 75], "confidence": 0.96, "source_image_id": "img-2"},
        {"text": "Mfg Date:", "bbox": [10, 200, 120, 230], "confidence": 0.95, "source_image_id": "img-1"},
        {"text": "05/2026", "bbox": [10, 240, 120, 270], "confidence": 0.96, "source_image_id": "img-2"},
        {"text": "Net Quantity: 500 g", "bbox": [20, 300, 220, 340], "confidence": 0.97, "source_image_id": "img-1"},
        {"text": "Mfd by: Acme Corp", "bbox": [20, 360, 240, 400], "confidence": 0.98, "source_image_id": "img-2"},
    ]

    decls = {d.field_name: d for d in extractor.extract(cross_image_blocks, image_id="scan-fallback")}
    assert decls["MRP"].extraction_status == "MISSING"
    assert decls["MANUFACTURING_DATE"].extraction_status == "MISSING"
    assert decls["NET_QUANTITY"].extraction_status == "FOUND"
    assert decls["NET_QUANTITY"].source_image_id == "img-1"
    assert decls["MANUFACTURER"].extraction_status == "FOUND"
    assert decls["MANUFACTURER"].source_image_id == "img-2"

    # Control: when both blocks share the same source_image_id, they pair properly.
    same_image_blocks = [
        {"text": "MRP", "bbox": [10, 10, 80, 40], "confidence": 0.95, "source_image_id": "img-1"},
        {"text": "250.00", "bbox": [10, 45, 130, 75], "confidence": 0.96, "source_image_id": "img-1"},
        {"text": "Mfg Date:", "bbox": [10, 200, 120, 230], "confidence": 0.95, "source_image_id": "img-1"},
        {"text": "05/2026", "bbox": [10, 240, 120, 270], "confidence": 0.96, "source_image_id": "img-1"},
    ]
    same_decls = {d.field_name: d for d in extractor.extract(same_image_blocks)}
    assert same_decls["MRP"].extraction_status == "FOUND"
    assert same_decls["MRP"].normalized_value == 250.0
    assert same_decls["MRP"].source_image_id == "img-1"
    assert same_decls["MANUFACTURING_DATE"].extraction_status == "FOUND"
    assert same_decls["MANUFACTURING_DATE"].normalized_value == "2026-05"
    assert same_decls["MANUFACTURING_DATE"].source_image_id == "img-1"


@patch("clients.ocr_client.OCRClient.extract_text", new_callable=AsyncMock)
@patch("services.rag.retriever.Retriever.retrieve")
def test_multi_image_provenance_and_spatial_isolation_end_to_end(
    mock_retrieve, mock_extract_text, client
):
    img1_id = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1"
    img2_id = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbb2"

    async def fake_ocr(image_path: str, image_id: str):
        if image_path.endswith("_rot.jpg"):
            return {"success": True, "image_id": image_id, "text_blocks": []}
        if image_id == img1_id:
            return {
                "success": True,
                "image_id": image_id,
                "text_blocks": [
                    {"text": "MRP", "bbox": [10, 10, 80, 40], "confidence": 0.95},
                    {"text": "Net Quantity: 500 g", "bbox": [10, 100, 220, 140], "confidence": 0.98},
                    {"text": "Exp Date: 10/2027", "bbox": [10, 160, 210, 190], "confidence": 0.97},
                ],
            }
        return {
            "success": True,
            "image_id": image_id,
            "text_blocks": [
                {"text": "250.00", "bbox": [10, 45, 130, 75], "confidence": 0.96},
                {"text": "Mfd by: Acme Foods India", "bbox": [20, 120, 260, 160], "confidence": 0.99},
                {"text": "Exp Date: 10/2027", "bbox": [20, 200, 220, 230], "confidence": 0.97},
            ],
        }

    mock_extract_text.side_effect = fake_ocr
    mock_retrieve.return_value = RetrievalResult(
        query="q",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[
            RetrievedChunk(
                rule_id="LM-005",
                text="Requires MRP, Net Quantity, and Manufacturer.",
                score=0.95,
                source_document="Rules",
                source_section="Rule 6",
                corpus_hash="h",
                chunk_index=0,
            )
        ],
        corpus_hash="h",
    )

    img_bytes = _make_jpeg_bytes((800, 600))
    resp = client.post(
        "/ai/analyze",
        data={
            "scan_id": "SCAN-MULTI",
            "metadata": json.dumps({"image_ids": [img1_id, img2_id]}),
        },
        files=[
            ("images", ("front.jpg", img_bytes, "image/jpeg")),
            ("images", ("back.jpg", img_bytes, "image/jpeg")),
        ],
    )
    assert resp.status_code == 200
    data = resp.json()

    raw_by_text = {b["text"]: b for b in data["raw_ocr_blocks"]}
    assert raw_by_text["Net Quantity: 500 g"]["source_image_id"] == img1_id
    assert raw_by_text["Mfd by: Acme Foods India"]["source_image_id"] == img2_id

    decls = {d["field_name"]: d for d in data["declarations"]}
    assert decls["NET_QUANTITY"]["source_image_id"] == img1_id
    assert decls["NET_QUANTITY"]["bounding_box"] == [10, 100, 220, 140]
    assert decls["MANUFACTURER"]["source_image_id"] == img2_id
    assert decls["MANUFACTURER"]["bounding_box"] == [20, 120, 260, 160]
    # "MRP" (img1) and "250.00" (img2) at adjacent coords must NOT pair across images
    assert decls["MRP"]["extraction_status"] == "MISSING"

    # Also verify explicit image_ids form parameter and fallback distinct per-image IDs
    resp_form = client.post(
        "/ai/analyze",
        data={"scan_id": "SCAN-FORM-IDS", "image_ids": [img1_id, img2_id]},
        files=[
            ("images", ("front.jpg", img_bytes, "image/jpeg")),
            ("images", ("back.jpg", img_bytes, "image/jpeg")),
        ],
    )
    assert resp_form.status_code == 200
    decls_form = {d["field_name"]: d for d in resp_form.json()["declarations"]}
    assert decls_form["NET_QUANTITY"]["source_image_id"] == img1_id
    assert decls_form["MANUFACTURER"]["source_image_id"] == img2_id
    assert decls_form["MRP"]["extraction_status"] == "MISSING"

    # Blank/whitespace image_ids form input must fall back to metadata["image_ids"]
    resp_blank_form = client.post(
        "/ai/analyze",
        data={
            "scan_id": "SCAN-BLANK-FORM",
            "image_ids": ["", "   "],
            "metadata": json.dumps({"image_ids": [img1_id, img2_id]}),
        },
        files=[
            ("images", ("front.jpg", img_bytes, "image/jpeg")),
            ("images", ("back.jpg", img_bytes, "image/jpeg")),
        ],
    )
    assert resp_blank_form.status_code == 200
    decls_blank = {d["field_name"]: d for d in resp_blank_form.json()["declarations"]}
    assert decls_blank["NET_QUANTITY"]["source_image_id"] == img1_id
    assert decls_blank["MANUFACTURER"]["source_image_id"] == img2_id


def test_resolve_request_image_ids_blank_fallback_and_positional_preservation():
    meta = json.dumps({"image_ids": ["meta-1", "meta-2"]})

    # All-blank form inputs fall back completely to metadata["image_ids"]
    assert _resolve_request_image_ids(2, "SCAN-1", meta, ["", "   "]) == ["meta-1", "meta-2"]
    assert _resolve_request_image_ids(2, "SCAN-1", meta, ['["", " "]']) == ["meta-1", "meta-2"]

    # Extra blank entry alongside image_count valid IDs normalizes cleanly to positional match
    assert _resolve_request_image_ids(2, "SCAN-1", None, [" ", "form-1", "form-2"]) == [
        "form-1",
        "form-2",
    ]

    # Partial sparse form entry preserves slot 1 for form-2 rather than shifting to slot 0
    assert _resolve_request_image_ids(2, "SCAN-1", None, ["", "form-2"]) == [
        "SCAN-1_img_0",
        "form-2",
    ]
