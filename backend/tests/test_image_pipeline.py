"""Image-side modules tested without loading the PaddleOCR model (a fake backend is injected)."""
import json

import cv2
import numpy as np
import pytest

from app.config import Settings
from app.extraction import llm_extractor
from app.extraction.extractor import extract
from app.ocr import preprocess, visual
from app.ocr.ocr_engine import OcrEngine, set_ocr_engine
from app.pipeline import analyze_image
from tests.conftest import lines_from_spec


class FakeBackend:
    name = "fake-ocr"

    def __init__(self, items):
        self.items = items

    def recognize(self, image):
        return self.items


def _label_png(text_lines):
    img = np.full((600, 800, 3), 255, np.uint8)
    for i, t in enumerate(text_lines):
        cv2.putText(img, t, (30, 60 + i * 50), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
    ok, buf = cv2.imencode(".png", img)
    return buf.tobytes()


def test_decode_rejects_garbage():
    with pytest.raises(preprocess.ImageDecodeError):
        preprocess.decode_image(b"not an image")
    with pytest.raises(preprocess.ImageDecodeError):
        preprocess.decode_image(b"")


def test_quality_levels():
    sharp = preprocess.decode_image(_label_png(["Net Wt 500 g", "MRP Rs 50"]))
    assert preprocess.assess_quality(sharp).quality == "good"
    blurred = cv2.GaussianBlur(sharp, (41, 41), 0)
    q = preprocess.assess_quality(blurred)
    assert q.quality == "poor" and "very blurry" in q.issues
    dark = (sharp * 0.1).astype(np.uint8)
    assert "too dark" in preprocess.assess_quality(dark).issues


def test_ocr_confidence_folds_into_quality():
    q = preprocess.assess_quality(preprocess.decode_image(_label_png(["abc"])))
    assert preprocess.apply_ocr_confidence(q, [0.4, 0.5]).quality == "poor"
    assert preprocess.apply_ocr_confidence(q, []).quality == "poor"
    assert preprocess.apply_ocr_confidence(q, [0.98]).mean_ocr_confidence == 0.98


def test_prepare_scales_small_images_up():
    small = np.full((300, 400, 3), 255, np.uint8)
    prep = preprocess.prepare_for_ocr(small, preprocess.assess_quality(small))
    assert prep.scale == 2.0 and prep.image.shape[:2] == (600, 800)


def test_engine_maps_boxes_back_to_original_scale():
    engine = OcrEngine(backend_factory=lambda: FakeBackend([
        ([[20, 40], [220, 40], [220, 80], [20, 80]], "MRP Rs 50", 0.93),
        ([[20, 0], [200, 0], [200, 30], [20, 30]], "Net Wt 5 g", 0.99),
    ]))
    lines = engine.run(np.zeros((10, 10, 3), np.uint8), scale=2.0)
    assert [ln.text for ln in lines] == ["Net Wt 5 g", "MRP Rs 50"]  # reading order
    assert lines[1].bbox == [10.0, 20.0, 110.0, 40.0]
    assert engine.ready and engine.name == "fake-ocr"


def test_colour_dot_and_contrast():
    img = np.full((400, 400, 3), 255, np.uint8)
    cv2.rectangle(img, (20, 20), (60, 60), (0, 140, 0), 2)
    cv2.circle(img, (40, 40), 12, (0, 170, 0), -1)
    dots = visual.detect_colour_dots(img)
    assert dots and dots[0].colour == "green" and dots[0].in_top_region
    cv2.putText(img, "MRP 50", (100, 300), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 3)
    assert visual.contrast_ratio(img, [95, 265, 260, 310]) > 15
    grey = np.full((100, 300, 3), 200, np.uint8)
    cv2.putText(grey, "MRP 50", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (170, 170, 170), 3)
    assert visual.contrast_ratio(grey, [5, 20, 200, 80]) < 2


def test_barcode_backend_never_raises():
    barcodes, backend = visual.detect_barcodes(np.full((100, 100, 3), 255, np.uint8))
    assert backend in ("pyzbar", "opencv", "none") and barcodes == []


def test_llm_disabled_by_default(ruleset):
    pk = extract(lines_from_spec(["Detergent Powder"]), ruleset)
    out, filled, warnings = llm_extractor.fill_missing(pk, settings=Settings(enable_llm=False))
    assert out is pk and filled == [] and warnings == []


def test_llm_values_must_appear_in_ocr_text(ruleset):
    pk = extract(lines_from_spec(["Detergent Powder", "Weight 500 grams approx pack", "Sold by ACME"]), ruleset)
    reply = json.dumps({"net_quantity": "500 grams", "mrp": "Rs 99", "manufacturer_name": None})
    out, filled, warnings = llm_extractor.fill_missing(pk, generate=lambda prompt: reply)
    assert filled == ["net_quantity"]
    assert out.fields["net_quantity"].source == "llm"
    assert out.fields["net_quantity"].parsed["quantity"]["base_value"] == 500
    assert any("mrp" in w for w in warnings)


def test_llm_failure_is_a_warning(ruleset):
    pk = extract(lines_from_spec(["Detergent Powder"]), ruleset)

    def boom(prompt):
        raise TimeoutError("slow")

    out, filled, warnings = llm_extractor.fill_missing(pk, generate=boom)
    assert out is pk and filled == [] and "TimeoutError" in warnings[0]


def test_analyze_image_with_fake_ocr(ruleset):
    items = [
        ([[30, 20], [300, 20], [300, 60], [30, 60]], "Detergent Powder", 0.99),
        ([[30, 80], [300, 80], [300, 110], [30, 110]], "Net Wt 500 g", 0.98),
        ([[30, 130], [500, 130], [500, 160], [30, 160]], "MRP Rs 120 (incl. of all taxes)", 0.97),
    ]
    set_ocr_engine(OcrEngine(backend_factory=lambda: FakeBackend(items)))
    try:
        report = analyze_image(ruleset, _label_png(["x"]), filename="t.png", persist=False)
    finally:
        set_ocr_engine(None)
    by_id = {r.rule_id: r.status for r in report.results}
    assert by_id["R6_1_c"] == "DETECTED" and by_id["R6_1_e"] == "DETECTED"
    assert by_id["R6_2"] == "MISSING"
    assert report.ocr.engine == "fake-ocr" and len(report.ocr.lines) == 3
    assert report.rules_version == ruleset.rules_version and report.disclaimer
