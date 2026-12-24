import pytest

from app.engine.facts_builder import ASSUMED_FALSE, FactValidationError, build_facts, coerce_user_facts
from app.extraction.extractor import extract
from tests.conftest import lines_from_spec


def _facts(ruleset, lines, user=None):
    return build_facts(ruleset, extract(lines_from_spec(lines), ruleset), user)


def test_defaults_and_sources(ruleset):
    fr = _facts(ruleset, ["Some text without declarations"])
    assert fr.facts["package_type"] == "retail" and fr.sources["package_type"] == "default"
    assert fr.facts["commodity_category"] == "unknown" and fr.sources["commodity_category"] == "unknown"
    assert fr.facts["qty_kind"] == "unknown"
    for name in ASSUMED_FALSE:
        assert fr.facts[name] is False
    assert fr.sources["sold_via_ecommerce"] == "assumed"
    assert set(fr.facts) == set(ruleset.fact_definitions)


def test_auto_facts_from_packet(ruleset):
    fr = _facts(ruleset, ["Toilet Soap", "Net Wt 125 g", "Imported by: X Traders Pvt. Ltd., Chennai 600001"])
    assert fr.facts["commodity_category"] == "cosmetic_toiletry"
    assert fr.facts["is_third_schedule_item"] is True
    assert fr.facts["is_imported"] is True and fr.sources["is_imported"] == "auto"
    assert fr.facts["net_qty_base_value"] == 125 and fr.facts["package_capacity_cc"] == 125


def test_user_overrides_win(ruleset):
    fr = _facts(ruleset, ["Toilet Soap", "Net Wt 125 g"], {"commodity_category": "general", "pdp_area_cm2": "80",
                                                          "sold_via_ecommerce": "true"})
    assert fr.facts["commodity_category"] == "general" and fr.sources["commodity_category"] == "user"
    assert fr.facts["pdp_area_cm2"] == 80.0
    assert fr.facts["sold_via_ecommerce"] is True


def test_user_can_reset_to_unknown(ruleset):
    fr = _facts(ruleset, ["Toilet Soap"], {"commodity_category": "unknown"})
    assert fr.facts["commodity_category"] == "unknown" and fr.sources["commodity_category"] == "unknown"


def test_invalid_user_facts(ruleset):
    with pytest.raises(FactValidationError) as exc:
        coerce_user_facts(ruleset, {"commodity_category": "spaceship", "is_imported": "maybe", "pdp_area_cm2": "big",
                                    "no_such_fact": 1})
    assert len(exc.value.errors) == 4


def test_food_implies_shelf_life(ruleset):
    fr = _facts(ruleset, ["Basmati Rice", "Net Wt 1 kg"])
    assert fr.facts["commodity_category"] == "food"
    assert fr.facts["may_become_unfit_for_human_consumption"] is True
    assert fr.facts["is_fourth_schedule_item"] is False


def test_fourth_schedule(ruleset):
    fr = _facts(ruleset, ["Mustard Oil", "Net Vol 1 L"])
    assert fr.facts["is_fourth_schedule_item"] is True
    assert "Edible oil" in fr.notes["is_fourth_schedule_item"]
