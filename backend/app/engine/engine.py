"""Rule engine: evaluates every in-force rule of rules.json against a packet and a fact set."""
from __future__ import annotations

from typing import Any, Optional

from app.engine.conditions import Tri, describe, evaluate
from app.engine.validators import VALIDATORS, EvalContext, Outcome, evidence_of, manual_finding
from app.rules_loader import NON_AUTOMATIC_TYPES, RuleSet, condition_facts, iter_leaves
from app.schemas import (
    UNKNOWN,
    EngineOutput,
    FactsResult,
    GlobalFlag,
    ImageQuality,
    Packet,
    RuleResult,
    Summary,
    VisualSignals,
)

# where to look for weak sightings when a rule's own field has no anchor group
CANDIDATE_GROUPS: dict[str, list[str]] = {
    "manufacturer_address": ["manufacturer_details", "packer_details", "importer_details"],
    "manufacturer_name": ["manufacturer_details"],
    "indian_packer_or_importer": ["packer_details", "importer_details"],
    "best_before_or_use_by": ["best_before_or_use_by"],
}


def rule_subfields(rule: dict[str, Any]) -> list[str]:
    """Every packet subfield a rule reads."""
    params = rule["check_params"]
    names: list[str] = []
    for key in ("subfields", "fallback_subfields", "applies_to_subfields"):
        names += params.get(key, []) or []
    for group in params.get("subfields_any_of", []) or []:
        names += group
    return list(dict.fromkeys(names))


def _confirm(facts: tuple[str, ...] | list[str]) -> str:
    return ", ".join(facts)


def _base_result(rule: dict[str, Any]) -> dict[str, Any]:
    params = rule["check_params"]
    depends: list[str] = []
    for cond in [rule["applicable_when"], rule["exempt_when"]] + [c["when"] for c in rule.get("special_cases", [])]:
        for f in condition_facts(cond):
            if f not in depends:
                depends.append(f)
    for f in params.get("requires_facts", []):
        if f not in depends:
            depends.append(f)
    return dict(
        rule_id=rule["id"], rule_no=rule["rule_no"], sub_rule=rule["sub_rule"], chapter=rule["chapter"],
        title=rule["title"], field=rule["field"], requirement=rule["requirement"], severity=rule["severity"],
        check_mode=rule["check_mode"], validation_type=rule["validation_type"], depends_on_facts=depends,
        source_text=rule["source_text"], source_page=rule["source_page"], amendment_note=rule.get("amendment_note"),
        instruction=params.get("instruction"),
    )


def _exempt_reason(rule: dict[str, Any], facts: dict[str, Any]) -> str:
    emap = rule.get("exempt_reason_map")
    if emap:
        referenced = condition_facts(rule["exempt_when"])
        for key, text in emap.items():
            if key in referenced:
                leaves = [lf for lf in iter_leaves(rule["exempt_when"]) if lf["fact"] == key]
                if any(evaluate(lf, facts).is_true for lf in leaves):
                    return text
            elif any(facts.get(f) == key for f in referenced):
                return text
    return rule.get("exempt_reason") or f"Exempt: {describe(rule['exempt_when'])}."


def _global_exemption(ruleset: RuleSet, facts: dict[str, Any], flags: list[GlobalFlag]) -> Optional[dict[str, Any]]:
    for ex in ruleset.exemptions:
        t = evaluate(ex["exempt_when"], facts, default=False)
        if t.is_true:
            flags.append(GlobalFlag(id=ex["id"], level="info",
                                    message=f"Rule {ex['rule_no']} exemption applies ({ex['title']}): {ex['effect']}."))
            return ex
        if t.is_unknown:
            flags.append(GlobalFlag(id=ex["id"], level="warning", facts=list(t.unknown_facts),
                                    message=f"Rule {ex['rule_no']} exemption ({ex['title']}) may apply; confirm {_confirm(t.unknown_facts)}."))
    return None


def _chapter_ii_excluded(ruleset: RuleSet, facts: dict[str, Any], flags: list[GlobalFlag]) -> Optional[dict[str, Any]]:
    for ch in ruleset.chapter_applicability:
        t = evaluate(ch["not_applicable_when"], facts, default=False)
        if t.is_true:
            flags.append(GlobalFlag(id=ch["id"], level="info", message=f"Rule {ch['rule_no']}: {ch['effect']}"))
            return ch
        if t.is_unknown:
            flags.append(GlobalFlag(id=ch["id"], level="warning", facts=list(t.unknown_facts),
                                    message=f"Rule {ch['rule_no']} ({ch['title']}) could not be decided; confirm {_confirm(t.unknown_facts)}."))
    return None


def _collect_overrides(ruleset: RuleSet, facts: dict[str, Any]) -> dict[str, dict[str, Any]]:
    overrides: dict[str, dict[str, Any]] = {}
    for rule in ruleset.rules:
        ov = rule["check_params"].get("overrides")
        if not ov:
            continue
        if evaluate(rule["applicable_when"], facts).is_true and not evaluate(rule["exempt_when"], facts, default=False).is_true:
            for target, params in ov.items():
                merged = overrides.setdefault(target, {})
                for k, v in params.items():
                    merged[k] = sorted(set(merged.get(k, [])) | set(v)) if isinstance(v, list) else v
    return overrides


def _adjust_for_ocr(rule: dict[str, Any], out: Outcome, ctx: EvalContext) -> Outcome:
    confs = [f.confidence for f in out.fields if f.source not in ("user",)]
    conf = min(confs) if confs else None
    if out.status == "DETECTED" and any(f.source == "llm" for f in out.fields):
        out.status = "REVIEW_REQUIRED"
        out.reason = f"Found only by the LLM fallback: {out.reason} Verify on the label."
        return out
    conflict = next((f.parsed["conflict"] for f in out.fields if (f.parsed or {}).get("conflict")), None)
    if conflict and out.status == "DETECTED":
        out.status = "REVIEW_REQUIRED"
        out.reason = f"Conflicting values on the packet: {' vs '.join(map(str, conflict[:3]))}. Confirm which one applies."
        return out
    if conf is not None and conf < ctx.threshold and (out.status == "DETECTED" or (out.status == "REVIEW_REQUIRED" and out.format_failure)):
        prefix = "Declaration found" if out.status == "DETECTED" else "A format issue was found"
        out.status = "OCR_UNCERTAIN"
        out.reason = f"{prefix} but OCR confidence {conf:.2f} is below {ctx.threshold:.2f}; verify on the label. ({out.reason})"
        return out
    if out.status == "MISSING":
        unreadable = [ctx.packet.uncertain(n) for n in rule_subfields(rule)]
        unreadable = [f for f in unreadable if f is not None]
        if unreadable:
            f = unreadable[0]
            out.status = "OCR_UNCERTAIN"
            out.reason = f"{(f.reason or 'label found, value unreadable').rstrip('.')}. Retake this area closer, in good light."
            out.evidence = [evidence_of("label", f)]
            out.fields = [f]
            return out
        groups = CANDIDATE_GROUPS.get(rule["field"], [rule["field"]])
        cands = [c for g in groups for c in ctx.packet.candidates.get(g, [])]
        if cands:
            c = max(cands, key=lambda c: c.score * c.confidence)
            out.status = "OCR_UNCERTAIN"
            out.reason = (f"Possible declaration seen (\"{c.text}\", anchor match {c.score:.0f}%, OCR confidence {c.confidence:.2f}) "
                          "but it could not be read reliably.")
        elif ctx.quality.quality == "poor":
            issues = ", ".join(ctx.quality.issues) or "low image quality"
            out.status = "OCR_UNCERTAIN"
            out.reason = f"Not found, but image quality is poor ({issues}); absence cannot be relied on. {out.reason}"
    return out


def evaluate_rules(
    ruleset: RuleSet,
    packet: Packet,
    facts_result: FactsResult,
    quality: Optional[ImageQuality] = None,
    visual: Optional[VisualSignals] = None,
    threshold: float = 0.80,
) -> EngineOutput:
    facts = facts_result.facts
    quality = quality or ImageQuality()
    visual = visual or VisualSignals()
    flags: list[GlobalFlag] = []

    if quality.unclear_photos and quality.quality != "poor":
        n = len(quality.unclear_photos)
        flags.append(GlobalFlag(id="image_quality", level="warning",
                                message=f"{n} of {quality.photos_total} photos {'is' if n == 1 else 'are'} unclear: "
                                        f"{', '.join(quality.unclear_photos)}. Retake {'it' if n == 1 else 'them'} closer, in good light."))
    elif quality.quality != "good":
        flags.append(GlobalFlag(id="image_quality", level="warning",
                                message=f"Image quality is {quality.quality} ({', '.join(quality.issues) or 'see metrics'}); results may be unreliable."))
    if facts.get("commodity_category", UNKNOWN) == UNKNOWN:
        flags.append(GlobalFlag(id="commodity_category", level="warning", facts=["commodity_category"],
                                message="Commodity category was not identified; several rules and exemptions depend on it. Select it in the facts panel."))
    assumed = [k for k, s in facts_result.sources.items() if s == "assumed"]
    if assumed:
        flags.append(GlobalFlag(id="assumed_facts", level="info", facts=assumed,
                                message=f"{len(assumed)} situational facts were assumed false (not visible on a label). Review them if any apply."))

    global_ex = _global_exemption(ruleset, facts, flags)
    chapter_ex = _chapter_ii_excluded(ruleset, facts, flags) if not global_ex else None
    ctx = EvalContext(ruleset=ruleset, packet=packet, facts=facts, quality=quality, visual=visual, threshold=threshold,
                      overrides=_collect_overrides(ruleset, facts))

    results: list[RuleResult] = []
    for rule in ruleset.rules:
        results.append(_evaluate_rule(rule, ctx, global_ex, chapter_ex))

    counts = {s: 0 for s in ("DETECTED", "MISSING", "REVIEW_REQUIRED", "NOT_APPLICABLE", "OCR_UNCERTAIN")}
    for r in results:
        counts[r.status] += 1

    app_reqs = counts["DETECTED"] + counts["MISSING"] + counts["REVIEW_REQUIRED"] + counts["OCR_UNCERTAIN"]
    compliance_score = (
        round(((counts["DETECTED"] * 1.0 + counts["REVIEW_REQUIRED"] * 0.5 + counts["OCR_UNCERTAIN"] * 0.5) / app_reqs) * 100, 1)
        if app_reqs > 0
        else None
    )

    summary = Summary(
        total=len(results),
        counts=counts,
        compliance_score=compliance_score,
        mandatory_missing=[r.rule_id for r in results if r.status == "MISSING" and r.severity == "mandatory"],
        needs_attention=[r.rule_id for r in results if r.status in ("MISSING", "REVIEW_REQUIRED", "OCR_UNCERTAIN")],
    )
    return EngineOutput(results=results, global_flags=flags, summary=summary)


def _evaluate_rule(rule: dict[str, Any], ctx: EvalContext, global_ex: Optional[dict[str, Any]],
                   chapter_ex: Optional[dict[str, Any]]) -> RuleResult:
    base = _base_result(rule)
    facts = ctx.facts

    def result(status: str, reason: str, **kw: Any) -> RuleResult:
        if "applicability" not in kw:
            kw["applicability"] = "NOT_APPLICABLE" if status == "NOT_APPLICABLE" else "APPLICABLE"
        if "found_value" in kw and "detected_value" not in kw:
            kw["detected_value"] = kw["found_value"]
        elif "detected_value" in kw and "found_value" not in kw:
            kw["found_value"] = kw["detected_value"]
        return RuleResult(**base, status=status, reason=reason, **kw)

    if global_ex:
        return result("NOT_APPLICABLE", f"Exempt under Rule {global_ex['rule_no']}: {global_ex['title']}.", applicability="NOT_APPLICABLE")
    if chapter_ex and rule["chapter"] == "II":
        return result("NOT_APPLICABLE", f"Chapter II does not apply (Rule {chapter_ex['rule_no']}).", applicability="NOT_APPLICABLE")

    app: Tri = evaluate(rule["applicable_when"], facts)
    if app.is_false:
        return result("NOT_APPLICABLE", f"Not applicable: requires {describe(rule['applicable_when'])}.", applicability="NOT_APPLICABLE")
    if app.is_unknown:
        return result("REVIEW_REQUIRED", f"Applicability depends on unknown fact(s); confirm {_confirm(app.unknown_facts)}.",
                      applicability="UNKNOWN", unknown_facts=list(app.unknown_facts))

    ex: Tri = evaluate(rule["exempt_when"], facts, default=False)
    if ex.is_true:
        return result("NOT_APPLICABLE", _exempt_reason(rule, facts), applicability="NOT_APPLICABLE", other_law_note=rule.get("other_law_note"))
    if ex.is_unknown:
        return result("REVIEW_REQUIRED", f"An exemption may apply; confirm {_confirm(ex.unknown_facts)}.",
                      applicability="UNKNOWN", unknown_facts=list(ex.unknown_facts), other_law_note=rule.get("other_law_note"))

    for case in rule.get("special_cases", []):
        t = evaluate(case["when"], facts, default=False)
        if t.is_true:
            return result(case["status"], case["reason"], applicability="APPLICABLE")
        if t.is_unknown:
            return result("REVIEW_REQUIRED", f"A special case may apply; confirm {_confirm(t.unknown_facts)}.",
                          applicability="UNKNOWN", unknown_facts=list(t.unknown_facts))

    if rule["check_mode"] == "manual" or rule["validation_type"] in NON_AUTOMATIC_TYPES:
        reason, unknown, checks, evidence = manual_finding(rule, ctx)
        ev_box = evidence[0].bbox if evidence else None
        ev_poly = evidence[0].polygon if evidence else None
        return result("REVIEW_REQUIRED", reason, applicability="APPLICABLE", unknown_facts=unknown, checks=checks,
                      evidence=evidence, ocr_box=ev_box, ocr_polygon=ev_poly)

    validator = VALIDATORS[rule["validation_type"]]
    params = dict(rule["check_params"])
    out = _adjust_for_ocr(rule, validator(rule, ctx, params), ctx)
    confs = [f.confidence for f in out.fields]
    
    detected_val = out.found_value
    source_img = None
    box = None
    poly = None
    if out.fields:
        f0 = out.fields[0]
        if detected_val is None:
            detected_val = f0.value if f0.value is not None else f0.raw_text
        source_img = getattr(f0, "primary_source", None) or (f0.source_images[0] if getattr(f0, "source_images", None) else None)
        box = f0.bbox
        poly = f0.polygon
    if not box and out.evidence:
        ev0 = out.evidence[0]
        box = ev0.bbox
        poly = ev0.polygon

    return result(
        out.status, out.reason, found_value=detected_val, detected_value=detected_val,
        confidence=round(min(confs), 4) if confs else None,
        source_image=source_img, ocr_box=box, ocr_polygon=poly, applicability="APPLICABLE",
        evidence=out.evidence, checks=out.checks, unknown_facts=out.unknown_facts,
    )
