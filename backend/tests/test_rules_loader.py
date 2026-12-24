import copy
import hashlib
import json

import pytest

from app.config import BACKEND_DIR
from app.rules_loader import (
    RulesValidationError,
    _load_schema,
    _schema_errors,
    _semantic_errors,
    condition_facts,
    load_rules,
    reload_ruleset,
)

RULES_PATH = BACKEND_DIR / "rules" / "rules.json"
SCHEMA_PATH = BACKEND_DIR / "rules" / "rules.schema.json"


@pytest.fixture(scope="module")
def raw():
    return json.loads(RULES_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def schema():
    return _load_schema(SCHEMA_PATH)


def test_rules_json_validates():
    rs = load_rules()
    assert rs.rules_version == "2026.09.30-1"
    assert rs.schema_version == "1.0.0"
    assert len(rs.rules) == 49
    assert set(rs.status_definitions) == {"DETECTED", "MISSING", "REVIEW_REQUIRED", "NOT_APPLICABLE", "OCR_UNCERTAIN"}


def test_loader_does_not_modify_rules_json():
    before = hashlib.sha256(RULES_PATH.read_bytes()).hexdigest()
    rs = load_rules()
    reload_ruleset()
    assert hashlib.sha256(RULES_PATH.read_bytes()).hexdigest() == before == rs.sha256


def test_indexes(raw):
    rs = load_rules()
    assert rs.rule("R6_1_e")["field"] == "mrp"
    assert "mfd by" in rs.anchors_by_field["manufacturer_details"]
    assert "mrp" in rs.anchors_by_field["mrp"]
    assert "consumer care" in rs.anchors_by_field["consumer_care"]
    assert [r["id"] for r in rs.rules] == [r["id"] for r in raw["rules"] if r["in_force"]]


def test_every_condition_fact_is_defined(raw):
    facts = set(raw["fact_definitions"])
    for rule in raw["rules"]:
        for cond in (rule["applicable_when"], rule["exempt_when"]):
            assert set(condition_facts(cond)) <= facts, rule["id"]


def test_schema_rejects_unknown_operator(raw, schema):
    bad = copy.deepcopy(raw)
    bad["rules"][0]["applicable_when"] = {"fact": "package_type", "equals": "retail"}
    assert _schema_errors(bad, schema)


def test_schema_rejects_leaf_with_two_operators(raw, schema):
    bad = copy.deepcopy(raw)
    bad["rules"][0]["applicable_when"] = {"fact": "package_type", "eq": "retail", "ne": "export"}
    assert _schema_errors(bad, schema)


def test_schema_rejects_missing_required_rule_key(raw, schema):
    bad = copy.deepcopy(raw)
    del bad["rules"][3]["source_page"]
    errs = _schema_errors(bad, schema)
    assert any("source_page" in e for e in errs)


def test_schema_rejects_bad_status_and_enum(raw, schema):
    bad = copy.deepcopy(raw)
    bad["rules"][0]["check_mode"] = "sometimes"
    bad["rules"][5]["check_params"]["fallback_status"] = "MAYBE"
    assert len(_schema_errors(bad, schema)) >= 2


def test_schema_rejects_unknown_top_level_key(raw, schema):
    bad = copy.deepcopy(raw)
    bad["extra"] = {}
    assert _schema_errors(bad, schema)


def test_semantic_undefined_fact(raw):
    bad = copy.deepcopy(raw)
    bad["rules"][0]["applicable_when"] = {"fact": "no_such_fact", "eq": True}
    assert any("undefined fact 'no_such_fact'" in e for e in _semantic_errors(bad))


def test_semantic_bad_enum_value(raw):
    bad = copy.deepcopy(raw)
    bad["rules"][1]["exempt_when"] = {"fact": "commodity_category", "eq": "foood"}
    assert any("foood" in e for e in _semantic_errors(bad))


def test_semantic_duplicate_id_and_bad_regex(raw):
    bad = copy.deepcopy(raw)
    bad["rules"][2]["id"] = bad["rules"][1]["id"]
    bad["rules"][5]["check_params"]["patterns"] = ["(unclosed"]
    errs = _semantic_errors(bad)
    assert any("duplicate ids" in e for e in errs)
    assert any("does not compile" in e for e in errs)


def test_semantic_unknown_override_target(raw):
    bad = copy.deepcopy(raw)
    r82 = next(r for r in bad["rules"] if r["id"] == "R8_2")
    r82["check_params"]["overrides"] = {"R99": {}}
    assert any("R99" in e for e in _semantic_errors(bad))


def test_load_rules_raises_with_all_errors(tmp_path, raw):
    bad = copy.deepcopy(raw)
    del bad["metadata"]["rules_version"]
    p = tmp_path / "rules.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(RulesValidationError) as exc:
        load_rules(p, SCHEMA_PATH)
    assert exc.value.errors


def test_load_rules_rejects_invalid_json(tmp_path):
    p = tmp_path / "rules.json"
    p.write_text("{not json", encoding="utf-8")
    with pytest.raises(RulesValidationError):
        load_rules(p, SCHEMA_PATH)
