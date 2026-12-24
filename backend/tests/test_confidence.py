"""Part C: overall screening confidence."""
import json

from app.pipeline import run_multi_image_text_pipeline, run_text_pipeline
from app.report.confidence import WEIGHTS, field_confidence, image_quality_score
from app.schemas import ImageEntry, ImageQuality, OcrLine
from tests.conftest import FIXTURES_DIR, lines_from_spec, load_fixture, quality_from


def _run(ruleset, name):
    fx = load_fixture(name)
    return run_text_pipeline(ruleset, lines_from_spec(fx["lines"]), fx.get("user_facts"), quality_from(fx.get("image_quality")))


def test_overall_is_the_weighted_formula_and_banded(ruleset):
    c = _run(ruleset, "01_compliant_detergent").engine.summary.confidence
    comps = {k: v for k, v in c.components.items() if v is not None}
    expected = round(sum(WEIGHTS[k] * v for k, v in comps.items()) / sum(WEIGHTS[k] for k in comps))
    assert c.overall == expected and c.basis == "screening"
    assert c.band == ("High" if c.overall >= 80 else "Medium" if c.overall >= 60 else "Low")
    assert set(c.components) == {"image_quality", "ocr_clarity", "extraction", "decisiveness"}
    assert c.meaning.startswith("How reliable this screening result is") and "NOT a compliance score" in c.meaning


def test_clean_label_scores_high_and_low_confidence_lowers_it(ruleset):
    good = _run(ruleset, "01_compliant_detergent").engine.summary.confidence
    low = _run(ruleset, "10_low_confidence_net_qty").engine.summary.confidence
    assert good.band == "High"
    assert low.components["ocr_clarity"] < good.components["ocr_clarity"]
    assert low.components["decisiveness"] < good.components["decisiveness"]


def test_field_confidence_never_above_ocr(ruleset):
    res = _run(ruleset, "01_compliant_detergent")
    for name, f in res.packet.fields.items():
        assert field_confidence(f) <= f.confidence + 1e-9, name
    assert res.engine.summary.confidence.fields  # per-field calibrated values are reported


def test_rule_confidence_is_the_field_confidence(ruleset):
    res = _run(ruleset, "01_compliant_detergent")
    r = next(r for r in res.engine.results if r.rule_id == "R6_1_e")
    assert r.confidence == field_confidence(res.packet.fields["mrp"])


def test_exemption_uses_classifier_confidence(ruleset):
    fx = json.loads((FIXTURES_DIR / "dermiford_drug.json").read_text(encoding="utf-8"))
    images = [ImageEntry(**{**im, "quality": ImageQuality(**im["quality"])}) for im in fx["images"]]
    res = run_multi_image_text_pipeline(ruleset, [OcrLine(**ln) for ln in fx["ocr_lines"]], images)
    c = res.engine.summary.confidence
    assert c.basis == "classification" and c.note == "Exemption decided by category; confirm category."
    assert c.overall == round(100 * res.facts.classification["confidence"])
    assert any("no readable text" in t and "Bottom" in t for t in c.tips)
    assert "Bottom" not in c.per_image  # a photo without text does not drag the average down


def test_missing_fields_count_only_on_good_photos(ruleset):
    spec = ["Detergent Powder", "Net Wt. 500 g"]
    good = run_text_pipeline(ruleset, lines_from_spec(spec), quality=quality_from(None)).engine.summary.confidence
    poor = run_text_pipeline(ruleset, lines_from_spec(spec), quality=quality_from({"quality": "poor"})).engine.summary.confidence
    assert good.components["extraction"] < poor.components["extraction"]


def test_image_quality_component():
    sharp = ImageQuality(blur_score=500, brightness=180, glare_fraction=0.0, mean_ocr_confidence=0.95)
    blurry = ImageQuality(blur_score=20, brightness=180, glare_fraction=0.0, mean_ocr_confidence=0.6)
    glare = ImageQuality(blur_score=500, brightness=180, glare_fraction=0.08, mean_ocr_confidence=0.95)
    assert image_quality_score(sharp, 24) == 100
    assert image_quality_score(blurry, 24) < 70
    assert image_quality_score(glare, 24) < image_quality_score(sharp, 24)
    assert image_quality_score(sharp, 6) < image_quality_score(sharp, 24)  # tiny text


def test_tips_name_the_weak_spot(ruleset):
    res = run_text_pipeline(ruleset, lines_from_spec(["Detergent Powder", "Mfg.Date", "Batch No.", "MRP 4", "Per Unit"]),
                            quality=quality_from(None))
    tips = " ".join(res.engine.summary.confidence.tips)
    assert "could not be read" in tips
