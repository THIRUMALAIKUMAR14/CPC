"""Regression tests for the bugs found with the real Dermiford Cream packet (Part A of the fix list)."""
import json

import pytest

from app import normalizers as nz
from app.engine.facts_builder import build_facts
from app.extraction import vocab
from app.extraction.extractor import extract
from app.extraction.layout import build_layout, detect_rotation
from app.extraction.validate import entity_name, is_label_word, validate_date, validate_mrp
from app.ocr import preprocess
from app.pipeline import _combined_quality, run_multi_image_text_pipeline, run_text_pipeline
from app.schemas import ImageEntry, ImageQuality, OcrLine
from tests.conftest import FIXTURES_DIR, lines_from_spec, quality_from


@pytest.fixture(scope="module")
def dermiford(ruleset):
    fx = json.loads((FIXTURES_DIR / "dermiford_drug.json").read_text(encoding="utf-8"))
    images = [ImageEntry(**{**im, "quality": ImageQuality(**im["quality"])}) for im in fx["images"]]
    lines = [OcrLine(**ln) for ln in fx["ocr_lines"]]
    return fx, run_multi_image_text_pipeline(ruleset, lines, images, fx["user_facts"])


# ------------------------------------------------------------------ the real packet, end to end

def test_dermiford_regression_fixture(dermiford, ruleset):
    fx, res = dermiford
    facts, fields = res.facts.facts, res.packet.fields
    assert facts["package_type"] == "retail"
    assert facts["commodity_category"] in fx["expected_category_in"]
    if facts["commodity_category"] == "drug":
        assert {r.status for r in res.engine.results} == {"NOT_APPLICABLE"}
        assert any(g.id == "R26_c" for g in res.engine.global_flags)
    for name, sub in fx["expected_field_contains"].items():
        assert sub.lower() in str(fields[name].value).lower()
    for name, bad in fx["forbidden_field_values"].items():
        f = fields.get(name)
        assert f is None or f.state == "uncertain" or str(f.value).strip() not in bad, name


def test_dermiford_no_garbage_values(dermiford):
    _, res = dermiford
    for name, f in res.packet.fields.items():
        if f.state == "found" and isinstance(f.value, str):
            assert not is_label_word(f.value), f"{name}={f.value!r} is a label word"


# ------------------------------------------------------------------ A1 package type

def test_a1_package_type_defaults_to_retail_with_reason(ruleset):
    fr = build_facts(ruleset, extract(lines_from_spec(["Premium Tea", "Exporters of fine teas since 1950", "Export quality"]), ruleset))
    assert fr.facts["package_type"] == "retail" and fr.sources["package_type"] == "default"
    assert "Retail (default)" in fr.notes["package_type"]


@pytest.mark.parametrize("text, expected", [("FOR EXPORT ONLY", "export"), ("Not for sale in India", "export"),
                                            ("WHOLESALE PACKAGE", "wholesale")])
def test_a1_explicit_wording_sets_package_type_with_evidence(ruleset, text, expected):
    fr = build_facts(ruleset, extract(lines_from_spec(["Detergent Powder", text]), ruleset))
    assert fr.facts["package_type"] == expected and fr.sources["package_type"] == "auto"
    assert text in fr.notes["package_type"]  # the evidence line is shown in the facts panel


def test_a1_user_choice_is_labelled_as_override(ruleset):
    fr = build_facts(ruleset, extract(lines_from_spec(["Detergent Powder"]), ruleset), {"package_type": "export"})
    assert fr.sources["package_type"] == "user" and "overrides detection" in fr.notes["package_type"]


# ------------------------------------------------------------------ A2 commodity category

def test_a2_schedule_h_cream_is_a_drug_not_a_device_or_cosmetic():
    r = vocab.classify_weighted([("Dermiford", 3), ("Cream", 3), ("SCHEDULE H PRESCRIPTION DRUG-CAUTION", 1),
                                 ("Clobetasol Propionate IP 0.05%w/w", 1), ("Mfg.Lic.No. L/17/2023", 1)])
    assert r["category"] == "drug" and r["confidence"] >= 0.8


def test_a2_device_needs_device_words_and_no_drug_signal():
    assert vocab.classify_weighted([("Disposable Syringe", 3), ("Medical device", 1)])["category"] == "medical_device_as_drug"
    assert vocab.classify_weighted([("Antiseptic Cream", 3), ("Schedule H drug", 1), ("Medical device", 1)])["category"] == "drug"


def test_a2_cosmetic_only_without_drug_signal():
    assert vocab.classify_weighted([("Face Cream", 3), ("For external use only", 1)])["category"] == "cosmetic_toiletry"


def test_a2_close_scores_stay_unknown(ruleset):
    r = vocab.classify_weighted([("Soap", 1), ("Biscuits", 1)])
    assert r["category"] is None and r["margin"] < 0.2
    fr = build_facts(ruleset, extract(lines_from_spec(["Soap", "Biscuits"]), ruleset))
    assert fr.facts["commodity_category"] == "unknown" and "confirm" in fr.notes["commodity_category"]


def test_a2_food_signals():
    assert vocab.classify_weighted([("Masala Mix", 3), ("FSSAI Lic. No. 10012345678901", 1), ("Ingredients: salt", 1)])["category"] == "food"


# ------------------------------------------------------------------ A3 label words are never values

def test_a3_label_words_rejected():
    for w in ["Batch No.", "Mfg.Date", "Expiry Date", "MRP", "Per Unit", "incl. of all taxes", "Date"]:
        assert is_label_word(w), w
    for v in ["05/2026", "Rs 120.00", "120.00 (incl. of all taxes)", "Leeford Healthcare Ltd."]:
        assert not is_label_word(v), v


def test_a3_anchor_without_value_is_uncertain_not_garbage(ruleset):
    res = run_text_pipeline(ruleset, lines_from_spec(["Detergent Powder", "Batch No.", "Mfg.Date", "Expiry Date", "MRP 4",
                                                      "Per Unit"]), quality=quality_from(None))
    f = res.packet.fields
    for name in ("mfg_date", "use_by", "mrp"):
        assert f[name].state == "uncertain" and "unreadable" in f[name].reason, name
        assert res.packet.get(name) is None
    by_id = {r.rule_id: r for r in res.engine.results}
    assert by_id["R6_1_e"].status == "OCR_UNCERTAIN" and "unreadable" in by_id["R6_1_e"].reason
    assert by_id["R6_1_d"].status == "OCR_UNCERTAIN"


def test_a3_plausibility():
    assert not validate_date("Mfg: 05/2099", "mfg").ok
    assert not validate_date("Mfg: 05/1999", "mfg").ok
    assert not validate_date("Exp 01/2024", "expiry", {"month": 5, "year": 2025}).ok
    assert validate_date("Exp 07/2027", "expiry", {"month": 8, "year": 2025}).ok
    assert not validate_mrp("0.50", True).ok
    assert not validate_mrp("Rs 20,00,000", True).ok
    assert not validate_mrp("4", True, confidence=0.59).ok and validate_mrp("4", True, confidence=0.59).uncertain
    assert not validate_mrp("120.00", False).ok  # no currency and no MRP label on the line
    assert validate_mrp("Rs 5", True).ok and validate_mrp("110.00", True).ok


def test_a3_refer_on_flap_hint(dermiford):
    _, res = dermiford
    assert "REFER ON FLAP" in res.packet.fields["mrp"].reason


# ------------------------------------------------------------------ A4 manufacturer name

def test_a4_name_is_the_entity_not_an_address_token(dermiford):
    _, res = dermiford
    assert res.packet.fields["manufacturer_name"].value == "Leeford Healthcare Ltd."
    addr = res.packet.fields["manufacturer_address"].value
    assert addr.startswith("At Plot No.777879-A") and "173205" in addr


def test_a4_entity_name_never_returns_address():
    assert entity_name("Tehsil-Baddi, Distt Solan") is None or "Tehsil" not in entity_name("Tehsil-Baddi, Distt Solan")
    assert entity_name("Plot No. 12, MIDC") is None
    assert entity_name("Leeford Healthcare Ltd., Plot 12") == "Leeford Healthcare Ltd."
    assert entity_name("Sunrise Foods Pvt. Ltd.") == "Sunrise Foods Pvt. Ltd."


def test_a4_plot_number_is_not_a_pin():
    assert nz.find_pin_codes("At Plot No.777879-A") == []
    assert nz.find_pin_codes("Distt.Solan HP-173205 India.") == ["173205"]


# ------------------------------------------------------------------ A5 blocks do not swallow unrelated text

def test_a5_care_block_stops_at_stop_words_and_name_is_never_a_url(ruleset):
    pk = extract(lines_from_spec([
        "Consumer Care: Visit us at www.example.in",
        "Ph: 1800-123-4567",
        "Composition: Clobetasol IP 0.05% w/w",
        "Schedule H Prescription Drug",
    ]), ruleset)
    name = pk.fields.get("consumer_care_name")
    assert name is None or "www" not in str(name.value)
    addr = pk.fields.get("consumer_care_address")
    assert addr is None or "Composition" not in str(addr.value)
    assert pk.fields["website"].value == "www.example.in"


def test_a5_dermiford_care_fields_clean(dermiford):
    _, res = dermiford
    f = res.packet.fields
    assert f["consumer_care_phone"].value == "1800-180-2322"
    assert f["consumer_care_email"].value == "customercare@leeford.in"
    assert "consumer_care_name" not in f or "www" not in str(f["consumer_care_name"].value)
    assert "consumer_care_address" not in f or "SCHEDULE" not in str(f["consumer_care_address"].value)
    assert f["website"].value == "www.leeford.in"


# ------------------------------------------------------------------ A6 confidence never above OCR

def test_a6_field_confidence_never_exceeds_ocr(dermiford):
    _, res = dermiford
    by_index = {ln.index: ln for ln in res.packet.lines}
    for name, f in res.packet.fields.items():
        if f.line_indices:
            assert f.confidence <= min(by_index[i].confidence for i in f.line_indices) + 1e-9, name
    assert res.packet.fields["language_detected"].confidence < 1.0


# ------------------------------------------------------------------ A7 image quality headline

def _entry(i, side, quality, lines, issues=()):
    return ImageEntry(index=i, filename=f"{side}.jpg", side=side, width=100, height=100, line_count=lines,
                      quality=ImageQuality(quality=quality, issues=list(issues)))


def test_a7_one_unclear_photo_does_not_make_the_packet_poor():
    q = _combined_quality([_entry(0, "Front", "good", 10), _entry(1, "Bottom", "poor", 0, ["no text recognised"]),
                           _entry(2, "Other", "poor", 2, ["very blurry"])], [0.95])
    assert q.quality == "fair" and q.photos_total == 3
    assert q.unclear_photos == ["Bottom (no text recognised)", "Other (very blurry)"]


def test_a7_all_photos_poor_is_poor():
    q = _combined_quality([_entry(0, "Front", "poor", 3, ["very blurry"]), _entry(1, "Back", "poor", 0, ["no text recognised"])], [0.5])
    assert q.quality == "poor"


def test_a7_flag_names_unclear_photos(dermiford):
    _, res = dermiford
    msg = next(g.message for g in res.engine.global_flags if g.id == "image_quality")
    assert msg.startswith("2 of 5 photos are unclear: Bottom (no text recognised), Other")


def test_a7_clear_text_overrides_blur_score():
    q = ImageQuality(quality="poor", issues=["very blurry"], blur_score=15.0)
    assert preprocess.apply_ocr_confidence(q, [0.99, 0.998]).quality == "good"
    assert preprocess.apply_ocr_confidence(q, [0.7]).quality == "poor"


# ------------------------------------------------------------------ layout (B3, used by A4/A5)

def test_layout_detects_rotated_photo_and_reads_in_order(dermiford):
    fx, _ = dermiford
    lines = [OcrLine(**ln) for ln in fx["ocr_lines"] if ln["image_index"] == 0]
    assert detect_rotation(lines) == 90
    rows = [r.text for r in build_layout(lines).rows]
    i = rows.index("Manufactured by:")
    assert rows[i + 2] == "Leeford Healthcare Ltd." and rows[i + 6].startswith("Distt.Solan")


def test_layout_keeps_columns_apart():
    lines = [
        OcrLine(index=0, text="Composition:", confidence=0.99, bbox=[10, 10, 130, 30]),
        OcrLine(index=1, text="Dosage: as directed", confidence=0.99, bbox=[400, 10, 600, 30]),
        OcrLine(index=2, text="Paracetamol IP 500 mg", confidence=0.99, bbox=[10, 35, 220, 55]),
        OcrLine(index=3, text="Store below 25C", confidence=0.99, bbox=[400, 35, 560, 55]),
    ]
    rows = [r.text for r in build_layout(lines).rows]
    assert rows == ["Composition:", "Paracetamol IP 500 mg", "Dosage: as directed", "Store below 25C"]


def test_product_name_is_the_repeated_brand(dermiford):
    _, res = dermiford
    assert res.packet.fields["product_name"].value == "Dermiford"
