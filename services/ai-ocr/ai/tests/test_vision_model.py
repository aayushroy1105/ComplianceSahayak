"""The optional vision model may only confirm what the OCR text holds, and may never lose it."""
import asyncio
import sys
import textwrap
import time

import pytest

from core.config import settings
from schemas.base import Declaration
from services.extraction.vision import apply_proposals, ground, read_with_vision


def block(text, x, y, width=200, height=30, image="front"):
    return {"text": text, "bbox": [x, y, x + width, y + height], "confidence": 0.9, "source_image_id": image}


def missing(*names):
    return [Declaration(field_name=name, confidence=0.0, extraction_status="MISSING") for name in names]


def merge(declarations, blocks, answer):
    merged, accepted = apply_proposals(declarations, blocks, {"front": answer})
    return {d.field_name: d for d in merged}, accepted


def test_words_and_figures_must_be_on_the_photo():
    blocks = [block("ROASTED", 10, 10), block("CHANA MASALA", 10, 45), block("Rs.117.95", 10, 500)]
    assert ground("PRODUCT_NAME", "Roasted Chana Masala", blocks)
    assert ground("PRODUCT_NAME", "Roasted Peanut Masala", blocks) is None
    assert ground("MRP", "MRP Rs. 117.95", blocks)[0] == "117.95"
    assert ground("MRP", "17.95", blocks) is None  # part of a longer figure
    assert ground("MRP", "3117.95", blocks) is None
    far = [block("ROASTED", 10, 10), block("CHANA", 10, 900)]
    assert ground("PRODUCT_NAME", "Roasted Chana", far) is None  # scattered words are not one printing


def test_a_grounded_value_is_left_for_the_officer():
    found, accepted = merge(missing("MRP", "NET_QUANTITY"), [block("MRP 45.00", 10, 10), block("250 g", 10, 60)],
                            {"mrp": "45.00", "net_quantity": "250 g"})
    assert accepted == 2
    for declaration in found.values():
        assert declaration.review_status == "NEEDS_REVIEW" and declaration.bounding_box
        assert declaration.source_image_id == "front"
    assert found["MRP"].normalized_value == 45.0
    assert (found["NET_QUANTITY"].normalized_value, found["NET_QUANTITY"].normalized_unit) == (250, "g")


def test_model_only_text_is_a_suggestion_never_a_value():
    found, accepted = merge(missing("MRP", "PRODUCT_NAME"), [block("M.R.P. T549", 10, 10)],
                            {"mrp": "3549.00", "product_name": "Green Gram"})
    assert accepted == 0
    assert found["MRP"].raw_value is None and found["MRP"].suggested_value == "3549.00"
    assert found["PRODUCT_NAME"].raw_value is None and found["PRODUCT_NAME"].suggested_value == "Green Gram"


def test_a_model_date_is_only_ever_a_suggestion():
    found, accepted = merge(missing("EXPIRY_DATE"), [block("EXP 09/31", 10, 10)], {"expiry_date": "09/31"})
    assert accepted == 0 and found["EXPIRY_DATE"].raw_value is None
    assert found["EXPIRY_DATE"].suggested_value == "09/31"
    known = Declaration(field_name="EXPIRY_DATE", raw_value="09/31", confidence=0.9, extraction_status="FOUND")
    found, _ = merge([known], [block("EXP 09/31", 10, 10)], {"expiry_date": "EXP. 09/31"})
    assert found["EXPIRY_DATE"].suggested_value is None


def test_the_title_that_names_the_commodity_stays():
    title = Declaration(field_name="PRODUCT_NAME", raw_value="DAILY CARE SHAMPOO", confidence=0.9,
                        extraction_status="FOUND")
    found, accepted = merge([title], [block("Ketoconazole", 10, 10)], {"product_name": "Ketoconazole"})
    assert accepted == 0 and found["PRODUCT_NAME"].raw_value == "DAILY CARE SHAMPOO"
    brand = title.model_copy(update={"raw_value": "SUNVALE"})
    found, accepted = merge([brand], [block("Chana Dal", 10, 10)], {"product_name": "Chana Dal"})
    assert accepted == 1 and found["PRODUCT_NAME"].raw_value == "Chana Dal"


@pytest.mark.parametrize("heading, accepted", [
    ("Manufactured by:", 1), ("Mfd. & Marketed by", 1), ("Marketed by:", 0),
    ("Manufactured for & Marketed by:", 0), ("For identification of the manufacturer see below", 0), ("", 0)])
def test_a_manufacturer_needs_a_maker_heading(heading, accepted):
    blocks = [block(heading, 10, 10, 400), block("Sunvale Foods Ltd.", 10, 50), block("Pune 411001", 10, 90)]
    found, got = merge(missing("MANUFACTURER"), blocks, {"manufacturer": "Sunvale Foods Ltd. Pune 411001"})
    assert got == accepted
    if accepted:
        assert found["MANUFACTURER"].raw_value == "Sunvale Foods Ltd."
        assert found["MANUFACTURER"].address == "Pune 411001"
    else:  # the words are on the pack, so this is not a "model only" reading either
        assert found["MANUFACTURER"].raw_value is None and found["MANUFACTURER"].suggested_value is None


def worker(tmp_path, monkeypatch, body):
    script = tmp_path / "worker.py"
    script.write_text(textwrap.dedent(body))
    monkeypatch.setattr(settings, "VLM_MODEL_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "VLM_PYTHON", sys.executable)
    monkeypatch.setattr(settings, "VLM_WORKER", str(script))


def run(declarations, blocks, seconds=30):
    return asyncio.run(read_with_vision(declarations, blocks, {"front": "front.jpg"}, time.monotonic() + seconds))


def test_off_without_a_model_folder(monkeypatch):
    monkeypatch.setattr(settings, "VLM_MODEL_DIR", "")
    declarations = missing("MRP")
    assert run(declarations, []) == (declarations, None)


@pytest.mark.parametrize("body, status", [
    ("raise SystemExit(1)", "failed"), ("print('not json')", "failed"), ("print('{}')", "failed"),
    ("import time; time.sleep(60)", "timeout")])
def test_a_broken_model_keeps_the_ocr_result(tmp_path, monkeypatch, body, status):
    worker(tmp_path, monkeypatch, body)
    monkeypatch.setattr(settings, "VLM_TIMEOUT_S", 1 if status == "timeout" else 30)
    declarations = missing("MRP")
    merged, report = run(declarations, [block("MRP 45.00", 10, 10)])
    assert merged == declarations and report["status"] == status


def test_a_working_model_is_merged(tmp_path, monkeypatch):
    worker(tmp_path, monkeypatch, 'print(\'{"answers": [{"mrp": "45.00"}], "peak_memory_gb": 1}\')')
    merged, report = run(missing("MRP"), [block("MRP 45.00", 10, 10)])
    assert report["status"] == "ran" and report["accepted"] == 1 and merged[0].normalized_value == 45.0
