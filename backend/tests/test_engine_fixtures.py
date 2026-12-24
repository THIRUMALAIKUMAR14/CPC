"""Every OCR fixture under tests/fixtures runs extractor -> facts -> engine and must give the expected statuses."""
import pytest

from app.pipeline import run_text_pipeline
from tests.conftest import fixture_names, lines_from_spec, load_fixture, quality_from


@pytest.mark.parametrize("name", fixture_names())
def test_fixture(name, ruleset):
    fx = load_fixture(name)
    res = run_text_pipeline(ruleset, lines_from_spec(fx["lines"]), user_facts=fx.get("user_facts"),
                            quality=quality_from(fx.get("image_quality")), threshold=0.80)
    by_id = {r.rule_id: r for r in res.engine.results}

    mismatches = []
    for rule_id, expected in fx["expected"].items():
        got = by_id[rule_id]
        if got.status != expected:
            mismatches.append(f"{rule_id}: expected {expected}, got {got.status} ({got.reason})")
    for fact, expected in fx.get("expected_facts", {}).items():
        if res.facts.facts.get(fact) != expected:
            mismatches.append(f"fact {fact}: expected {expected!r}, got {res.facts.facts.get(fact)!r}")
    for field, expected in fx.get("expected_fields", {}).items():
        f = res.packet.get(field)
        if f is None or str(f.value) != expected:
            mismatches.append(f"field {field}: expected {expected!r}, got {None if f is None else f.value!r}")
    flag_ids = {g.id for g in res.engine.global_flags}
    for flag in fx.get("expected_flags", []):
        if flag not in flag_ids:
            mismatches.append(f"flag {flag} not raised (got {sorted(flag_ids)})")
    assert not mismatches, f"{name}: {fx['description']}\n  " + "\n  ".join(mismatches)


@pytest.mark.parametrize("name", fixture_names())
def test_every_rule_gets_exactly_one_result(name, ruleset):
    fx = load_fixture(name)
    res = run_text_pipeline(ruleset, lines_from_spec(fx["lines"]), user_facts=fx.get("user_facts"),
                            quality=quality_from(fx.get("image_quality")))
    ids = [r.rule_id for r in res.engine.results]
    assert ids == [r["id"] for r in ruleset.rules]
    assert sum(res.engine.summary.counts.values()) == len(ruleset.rules)
    for r in res.engine.results:
        assert r.reason, r.rule_id
        # manual / visual rules never yield DETECTED automatically (rules.json metadata note)
        if r.check_mode == "manual" or r.validation_type in ("visual_check", "manual_review"):
            assert r.status in ("REVIEW_REQUIRED", "NOT_APPLICABLE"), r.rule_id
