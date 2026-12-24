import pytest

from app.engine.conditions import ConditionError, describe, evaluate

RETAIL = {"fact": "package_type", "eq": "retail"}
IMPORTED = {"fact": "is_imported", "eq": True}


def test_leaf_operators():
    f = {"n": 10, "c": "food", "b": False}
    assert evaluate({"fact": "n", "gt": 5}, f).is_true
    assert evaluate({"fact": "n", "gte": 10}, f).is_true
    assert evaluate({"fact": "n", "lt": 10}, f).is_false
    assert evaluate({"fact": "n", "lte": 10}, f).is_true
    assert evaluate({"fact": "c", "in": ["food", "drug"]}, f).is_true
    assert evaluate({"fact": "c", "not_in": ["food"]}, f).is_false
    assert evaluate({"fact": "c", "ne": "drug"}, f).is_true
    assert evaluate({"fact": "b", "eq": False}, f).is_true


def test_unknown_leaf():
    t = evaluate(IMPORTED, {"is_imported": "unknown"})
    assert t.is_unknown and t.unknown_facts == ("is_imported",)
    assert evaluate(IMPORTED, {}).is_unknown  # missing fact counts as unknown


def test_exists_is_never_unknown():
    assert evaluate({"fact": "x", "exists": True}, {"x": "unknown"}).is_false
    assert evaluate({"fact": "x", "exists": False}, {}).is_true
    assert evaluate({"fact": "x", "exists": True}, {"x": 0}).is_true


@pytest.mark.parametrize(
    "a, b, all_expected, any_expected",
    [
        (True, True, True, True),
        (True, False, False, True),
        (False, False, False, False),
        (True, None, None, True),
        (False, None, False, None),
        (None, None, None, None),
    ],
)
def test_kleene_truth_tables(a, b, all_expected, any_expected):
    def leaf(name, v):
        return {"fact": name, "eq": True}, ({name: v} if v is not None else {name: "unknown"})

    la, fa = leaf("a", a)
    lb, fb = leaf("b", b)
    facts = {**fa, **fb}
    assert evaluate({"all": [la, lb]}, facts).value is all_expected
    assert evaluate({"any": [la, lb]}, facts).value is any_expected


def test_unknown_facts_only_reported_when_result_depends_on_them():
    facts = {"package_type": "wholesale", "is_imported": "unknown"}
    t = evaluate({"all": [RETAIL, IMPORTED]}, facts)
    assert t.is_false and t.unknown_facts == ()
    facts["package_type"] = "retail"
    t = evaluate({"all": [RETAIL, IMPORTED]}, facts)
    assert t.is_unknown and t.unknown_facts == ("is_imported",)


def test_not_and_nested():
    facts = {"a": True, "b": "unknown"}
    assert evaluate({"not": {"fact": "a", "eq": True}}, facts).is_false
    assert evaluate({"not": {"fact": "b", "eq": True}}, facts).is_unknown
    nested = {"any": [{"all": [{"fact": "a", "eq": True}, {"fact": "b", "eq": True}]}, {"fact": "a", "eq": False}]}
    t = evaluate(nested, facts)
    assert t.is_unknown and t.unknown_facts == ("b",)


def test_none_condition_uses_default():
    assert evaluate(None, {}).is_true
    assert evaluate(None, {}, default=False).is_false


def test_errors():
    with pytest.raises(ConditionError):
        evaluate({"fact": "n", "gt": 1}, {"n": "text"})
    with pytest.raises(ConditionError):
        evaluate({"weird": []}, {})
    with pytest.raises(ConditionError):
        evaluate({"fact": "n", "eq": 1, "ne": 2}, {"n": 1})


def test_real_rules_json_conditions(ruleset):
    r3 = ruleset.chapter_applicability[0]["not_applicable_when"]
    assert evaluate(r3, {"qty_kind": "mass", "net_qty_base_value": 30000, "commodity_category": "general",
                         "not_for_retail_sale": False}).is_true
    t = evaluate(r3, {"qty_kind": "unknown", "net_qty_base_value": "unknown", "commodity_category": "general",
                      "not_for_retail_sale": False})
    assert t.is_unknown and set(t.unknown_facts) == {"qty_kind", "net_qty_base_value"}
    assert evaluate(r3, {"qty_kind": "unknown", "net_qty_base_value": "unknown", "commodity_category": "general",
                         "not_for_retail_sale": True}).is_true


def test_describe():
    assert describe({"all": [RETAIL, IMPORTED]}) == "(package_type = retail AND is_imported = true)"
    assert describe(None) == "always"
