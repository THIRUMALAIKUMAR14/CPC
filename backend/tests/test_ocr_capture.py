"""Part B: OCR capture (variants, merging, line splitting), OCR text fixes, candidate scoring.

Model-free tests run always. The real-photo test runs only with RUN_OCR_TESTS=1 (it loads PaddleOCR).
"""
import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from app.extraction.extractor import extract
from app.extraction.ocr_fix import fix_text
from app.ocr import enhance
from app.pipeline import run_text_pipeline
from tests.conftest import lines_from_spec, quality_from

EVAL_IMAGES = Path(__file__).resolve().parent.parent / "eval" / "images"


# ------------------------------------------------------------------ B4 OCR text normalisation

@pytest.mark.parametrize("raw, fixed", [
    ("Net Wt. 5OO 9", "Net Wt. 500 g"),
    ("MRF ? 110.00", "MRP ₹ 110.00"),
    ("MRP: R5 99.50", "MRP: ₹ 99.50"),
    ("072027", "07/2027"),
    ("Best Befor 12 months", "Best before 12 months"),
    ("Use Bv 07/2027", "Use by 07/2027"),
    ("care(at)leeford.in", "care@leeford.in"),
    ("2 kq", "2 kg"),
    ("500 mI", "500 ml"),
    ("1 Ltr", "1 L"),
    ("Leeford Healthcare Ltd..", "Leeford Healthcare Ltd."),
])
def test_ocr_fixes(raw, fixed):
    out, fixes = fix_text(raw)
    assert out == fixed and fixes


@pytest.mark.parametrize("text", [
    "MRP Rs 120.00", "Batch DLPS5059", "Email: customercare@leeford.in", "Pune 411019", "SOS soap", "79-B & 116, EPIP",
    "122025",  # could be a PIN code (Gurugram): no date context, so it stays
])
def test_ocr_fixes_leave_valid_text_alone(text):
    assert fix_text(text)[0] == text


def test_fixes_are_recorded_as_evidence(ruleset):
    pk = extract(lines_from_spec(["Detergent Powder", "Net Wt. 5OO 9"]), ruleset)
    f = pk.fields["net_quantity"]
    assert f.parsed["quantity"]["base_value"] == 500
    assert any("5OO" in fx for fx in f.parsed["ocr_fixes"])
    assert "5OO" in f.raw_text  # raw OCR text is kept


# ------------------------------------------------------------------ B2 merging / best reading / splitting

def test_merge_keeps_best_and_alternatives():
    a = enhance.RawLine([10, 10, 110, 30], "110.00", 0.97, "dot_join")
    b = enhance.RawLine([12, 11, 108, 31], "110.", 0.82, "original")
    c = enhance.RawLine([300, 10, 400, 30], "MRP", 0.99, "original")
    merged = enhance.merge_lines([a, b, c])
    assert sorted(m.text for m in merged) == ["110.00", "MRP"]
    best = next(m for m in merged if m.text == "110.00")
    assert best.alternatives[0]["text"] == "110."


def test_merge_drops_non_text_and_merged_multiline_boxes():
    big = enhance.RawLine([0, 0, 200, 100], "8768", 0.55, "dot_join")
    l1 = enhance.RawLine([5, 5, 190, 45], "08/2025", 0.91, "split:dot7")
    l2 = enhance.RawLine([5, 55, 190, 95], "07/2027", 0.88, "split:dot7")
    dots = enhance.RawLine([300, 0, 330, 20], ".:. .", 0.7, "adaptive")
    texts = sorted(m.text for m in enhance.merge_lines([big, l1, l2, dots]))
    assert texts == ["07/2027", "08/2025"]


def test_single_variant_noise_is_dropped():
    assert enhance.best_reading([0, 0, 10, 10], [("dot_join", "urpioy", 0.85)]) is None
    assert enhance.best_reading([0, 0, 10, 10], [("original", "MRP", 0.7)]).text == "MRP"
    two = enhance.best_reading([0, 0, 10, 10], [("adaptive", "Leeford", 0.95), ("clahe_sharp", "Leeford", 0.9)])
    assert two.text == "Leeford"


def test_split_merged_box_finds_both_lines():
    img = np.full((220, 520), 255, np.uint8)
    cv2.putText(img, "08/2025", (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 2, 0, 5)
    cv2.putText(img, "07/2027", (20, 170), cv2.FONT_HERSHEY_SIMPLEX, 2, 0, 5)
    seen = []

    def reader(crop):
        seen.append(crop.shape)
        return (f"line{len(seen)}", 0.9)

    lines = enhance.split_merged_box(img, [10, 20, 500, 200], reader)
    assert len(lines) == 2 and all(ln.variant.startswith("split") for ln in lines)
    assert lines[0].bbox[1] < lines[1].bbox[1]


def test_variants_and_tiles():
    img = np.full((600, 900, 3), 200, np.uint8)
    v = enhance.variants(img)
    assert set(v) == {"original", "clahe_sharp", "adaptive", "inverted", "dot_join"}
    assert all(x.shape == img.shape for x in v.values())
    t = enhance.tiles(img)
    assert len(t) == 4 and t[3][1] > 0 and t[3][2] > 0
    up, s = enhance.upscale_short_side(img, 1200)
    assert min(up.shape[:2]) == 1200 and s == 2.0


def test_devanagari_share():
    assert enhance.devanagari_share("अधिकतम खुदरा मूल्य") == 1.0
    assert enhance.devanagari_share("MRP") == 0.0


# ------------------------------------------------------------------ B5 candidate scoring

def test_anchor_on_same_line_scores_higher_than_pattern(ruleset):
    pk = extract(lines_from_spec(["Net Wt 500 g", "MRP Rs 120.00 (incl. of all taxes)"]), ruleset)
    anchored = pk.fields["mrp"].score
    pk2 = extract(lines_from_spec(["Detergent", "500 g"]), ruleset)
    assert anchored > 0.9 and pk2.fields["net_quantity"].score < 0.75
    assert pk.fields["net_quantity"].score > pk2.fields["net_quantity"].score


def test_unlabelled_flap_stamp_gives_dates_and_mrp(ruleset):
    from app.schemas import OcrLine

    # labels on one photo say 'REFER ON FLAP'; the flap photo has batch, two dates and a price with no labels
    flap = [OcrLine(index=100 + i, text=t, confidence=0.9, bbox=[10, 10 + 40 * i, 200, 36 + 40 * i], image_index=1)
            for i, t in enumerate(["DLPS5059", "08.2025", "07/2027", "110.00"])]
    pk = extract(lines_from_spec(["Batch No.", "Mfg. Date", "Expiry Date", "MRP", "REFER ON FLAP"]) + flap, ruleset)
    f = pk.fields
    assert f["mfg_date"].parsed["date"]["year"] == 2025 and f["mfg_date"].parsed["date"]["month"] == 8
    assert f["use_by"].parsed["date"]["year"] == 2027
    assert f["mrp"].parsed["money"]["amount"] == 110.0
    assert all(0.6 < f[k].score < 0.8 for k in ("mfg_date", "use_by", "mrp"))  # inferred: lower than a labelled value


def test_conflicting_mrps_need_review(ruleset):
    res = run_text_pipeline(ruleset, lines_from_spec(["Detergent Powder", "Net Wt. 500 g", "MRP Rs 120.00 (incl. of all taxes)",
                                                      "MRP Rs 99.00 (incl. of all taxes)"]), quality=quality_from(None))
    assert res.packet.fields["mrp"].parsed["conflict"] == ["Rs 120.00", "Rs 99.00"]
    r = next(r for r in res.engine.results if r.rule_id == "R6_1_e")
    assert r.status == "REVIEW_REQUIRED" and "Conflicting values" in r.reason


def test_alternatives_kept(ruleset):
    pk = extract(lines_from_spec(["MRP Rs 120.00 (incl. of all taxes)", "MRP Rs 99.00"]), ruleset)
    assert pk.fields["mrp"].alternatives and len(pk.fields["mrp"].alternatives) <= 3


def test_ocr_quadrilateral_polygon_and_scaling(ruleset):
    from app.ocr.ocr_engine import _as_lines, _to_raw

    # Simulate PaddleOCR returning 4-point quadrilateral polygons
    raw_paddle_items = [
        ([[100.0, 50.0], [300.0, 50.0], [300.0, 90.0], [100.0, 90.0]], "Organic Fertilizer", 0.98),
        ([[50.0, 120.0], [150.0, 120.0], [150.0, 160.0], [50.0, 160.0]], "5 kg", 0.95),
    ]
    raw_lines = _to_raw(raw_paddle_items, "original")
    assert len(raw_lines) == 2
    assert raw_lines[0].polygon == [[100.0, 50.0], [300.0, 50.0], [300.0, 90.0], [100.0, 90.0]]

    # Scale back by 2.0 (e.g. OCR input was 2x original image)
    scale_x, scale_y = 2.0, 2.0
    for ln in raw_lines:
        ln.bbox = [ln.bbox[0] / scale_x, ln.bbox[1] / scale_y, ln.bbox[2] / scale_x, ln.bbox[3] / scale_y]
        ln.polygon = [[p[0] / scale_x, p[1] / scale_y] for p in ln.polygon]

    ocr_lines = _as_lines(raw_lines)
    assert ocr_lines[0].polygon == [[50.0, 25.0], [150.0, 25.0], [150.0, 45.0], [50.0, 45.0]]
    assert ocr_lines[0].bbox == [50.0, 25.0, 150.0, 45.0]

    pk = extract(ocr_lines, ruleset)
    # Extracted field should have polygon and coordinate_system
    if "net_quantity" in pk.fields:
        nq = pk.fields["net_quantity"]
        assert nq.polygon is not None
        assert nq.coordinate_system == "original_image"


# ------------------------------------------------------------------ real photo (opt-in, loads PaddleOCR)

@pytest.mark.skipif(os.environ.get("RUN_OCR_TESTS") != "1" or not (EVAL_IMAGES / "dermiford_bottom.jpg").exists(),
                    reason="set RUN_OCR_TESTS=1 to run real-OCR tests")
def test_real_dot_matrix_flap_is_read():
    from app.ocr.ocr_engine import OcrEngine

    eng = OcrEngine()
    lines = eng.read(cv2.imread(str(EVAL_IMAGES / "dermiford_bottom.jpg"))).lines
    texts = " ".join(ln.text for ln in lines)
    assert "110.00" in texts
    assert "2025" in texts and "2027" in texts
