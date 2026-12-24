"""Validators, one per rules.json `validation_type`. All behaviour is driven by the rule's check_params."""
from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Callable, Optional

from app import normalizers as nz
from app.config import BACKEND_DIR
from app.engine.facts_builder import product_name_text
from app.extraction import vocab
from app.rules_loader import RuleSet
from app.schemas import (
    STATUS_ORDER,
    UNKNOWN,
    CheckOutcome,
    Evidence,
    ExtractedField,
    ImageQuality,
    Packet,
    Row,
    Status,
    VisualSignals,
)

LOW_CONTRAST_RATIO = 3.0
CAP_HEIGHT_OF_BOX = 0.72  # printed numeral height as a share of the OCR box height


@dataclass
class EvalContext:
    ruleset: RuleSet
    packet: Packet
    facts: dict[str, Any]
    quality: ImageQuality
    visual: VisualSignals
    threshold: float
    overrides: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass
class Outcome:
    status: Status
    reason: str
    found_value: Any = None
    evidence: list[Evidence] = field(default_factory=list)
    checks: list[CheckOutcome] = field(default_factory=list)
    fields: list[ExtractedField] = field(default_factory=list)
    unknown_facts: list[str] = field(default_factory=list)
    format_failure: bool = False  # a format check (not presence) produced the status


def worst(statuses: list[Status]) -> Status:
    return min(statuses, key=STATUS_ORDER.index)


def pretty(name: str) -> str:
    return name.replace("_", " ")


def evidence_of(name: str, f: ExtractedField) -> Evidence:
    value = f.value if isinstance(f.value, str) else (", ".join(map(str, f.value)) if isinstance(f.value, list) else str(f.value))
    return Evidence(subfield=name, text=f.raw_text or value, line_indices=f.line_indices, bbox=f.bbox,
                    polygon=f.polygon, confidence=f.confidence, source=f.source)


def evidence_of_row(row: Row, subfield: Optional[str] = None) -> Evidence:
    return Evidence(subfield=subfield, text=row.text, line_indices=row.line_indices, bbox=row.bbox,
                    confidence=row.confidence, source="row")


def _value_str(f: ExtractedField) -> str:
    return ", ".join(map(str, f.value)) if isinstance(f.value, list) else str(f.value)


def _found(ctx: EvalContext, names: list[str], status: Status, reason: str) -> Outcome:
    fields = [(n, ctx.packet.fields[n]) for n in names]
    notes = [f.note for _, f in fields if f.note]
    if notes:
        reason = reason + " " + " ".join(dict.fromkeys(notes))
    return Outcome(
        status=status,
        reason=reason,
        found_value={n: f.value for n, f in fields} if len(fields) > 1 else (fields[0][1].value if fields else None),
        evidence=[evidence_of(n, f) for n, f in fields],
        fields=[f for _, f in fields],
    )


def _pattern_rows(ctx: EvalContext, patterns: list[str], case_sensitive: bool = False) -> list[Row]:
    flags = 0 if case_sensitive else re.IGNORECASE
    return [r for r in ctx.packet.rows if any(re.search(p, r.text, flags) for p in patterns)]


# --------------------------------------------------------------------------- presence

def _presence_core(rule: dict[str, Any], ctx: EvalContext, params: dict[str, Any]) -> Outcome:
    pk = ctx.packet
    if "subfields_any_of" in params:
        partial: Optional[tuple[list[str], list[str]]] = None
        for group in params["subfields_any_of"]:
            present = [s for s in group if pk.get(s)]
            if len(present) == len(group):
                out = _found(ctx, group, "DETECTED", f"Found {', '.join(pretty(s) for s in group)}.")
                if params.get("address_country") == "India":
                    addr = next((s for s in group if s.endswith("_address")), None)
                    if addr and not nz.mentions_india(str(pk.fields[addr].value)):
                        out.status = "REVIEW_REQUIRED"
                        out.reason = f"{pretty(addr).capitalize()} found but not identified as an address in India."
                        out.format_failure = True
                return out
            if present and partial is None:
                partial = (group, present)
        if partial:
            group, present = partial
            missing = [s for s in group if s not in present]
            out = _found(ctx, present, "REVIEW_REQUIRED",
                         f"Partly found ({', '.join(map(pretty, present))}); missing {', '.join(map(pretty, missing))}.")
            return out
        options = "; ".join(" + ".join(map(pretty, g)) for g in params["subfields_any_of"])
        return Outcome("MISSING", f"None found of: {options}.")

    subfields: list[str] = list(params["subfields"])
    pattern_list = params.get("patterns") or ([params["pattern"]] if isinstance(params.get("pattern"), str) else [])
    # a declaration matched by the rule's own regex counts as present even if the extractor missed it
    if pattern_list and len(subfields) == 1 and not pk.get(subfields[0]):
        rows = _pattern_rows(ctx, pattern_list, case_sensitive=subfields[0] == "gm_marking")
        if rows:
            return Outcome("DETECTED", f"Found {pretty(subfields[0])} by pattern.", found_value=rows[0].text,
                           evidence=[evidence_of_row(rows[0], subfields[0])],
                           fields=[ExtractedField(value=rows[0].text, confidence=rows[0].confidence, source="pattern")])

    present = [s for s in subfields if pk.get(s)]
    missing = [s for s in subfields if s not in present]
    match = params.get("match", "all")
    if (match == "any" and present) or (match == "all" and not missing):
        return _found(ctx, present, "DETECTED", f"Found {', '.join(map(pretty, present))}.")
    if match == "all" and present:
        template = params.get("partial_reason_template", "Partly found; missing: {missing_subfields}")
        status = params.get("partial_status", "REVIEW_REQUIRED")
        return _found(ctx, present, status, template.format(missing_subfields=", ".join(map(pretty, missing))) + ".")

    fallback = [s for s in params.get("fallback_subfields", []) if pk.get(s)]
    if fallback:
        status = params.get("fallback_status", "DETECTED")
        reason = params.get("fallback_reason", f"Identified from {', '.join(map(pretty, fallback))}.")
        return _found(ctx, fallback, status, reason)

    status = params.get("status_if_absent", "MISSING")
    if status == "NOT_APPLICABLE":
        return Outcome(status, params.get("note", "Optional declaration not present."))
    return Outcome(status, f"Not found: {', '.join(map(pretty, subfields))}.")


def presence(rule: dict[str, Any], ctx: EvalContext, params: dict[str, Any]) -> Outcome:
    out = _presence_core(rule, ctx, params)
    if out.status != "DETECTED":
        return out
    pk = ctx.packet
    if "must_include_any" in params:
        langs = list(out.found_value or [])
        ok = bool(set(langs) & set(params["must_include_any"]))
        out.checks.append(CheckOutcome(check="must_include_any", passed=ok, status_on_fail=params.get("on_fail", "REVIEW_REQUIRED"),
                                       detail=f"detected: {', '.join(langs) or 'none'}"))
        names = {"en": "English", "hi": "Hindi (Devanagari)"}
        if ok:
            out.reason = f"Declarations are in {', '.join(names.get(x, x) for x in langs)}."
        else:
            out.status = params.get("on_fail", "REVIEW_REQUIRED")
            out.reason = f"Declarations not detected in {' or '.join(params['must_include_any'])} (detected: {', '.join(langs) or 'none'})."
            out.format_failure = True
    if params.get("position_check") == "top_of_pdp":
        f = pk.get("gm_marking")
        in_top = bool(f and f.parsed.get("in_top_region"))
        out.checks.append(CheckOutcome(check="top_of_pdp", passed=in_top, status_on_fail=params.get("position_status", "REVIEW_REQUIRED"),
                                       detail="in top quarter of label" if in_top else "not in top quarter of label"))
        if not in_top:
            out.status = params.get("position_status", "REVIEW_REQUIRED")
            out.reason = "'GM' found but not at the top of the principal display panel; confirm its position."
            out.format_failure = True
    expected_kind = params.get("net_quantity_kind_expected")
    if expected_kind:
        nq = pk.get("net_quantity")
        q = (nq.parsed or {}).get("quantity") if nq else None
        ok = bool(q and q["qty_kind"] == expected_kind)
        out.checks.append(CheckOutcome(check="net_quantity_kind", passed=ok, status_on_fail="REVIEW_REQUIRED",
                                       detail=f"declared as {q['qty_kind'] if q else 'unknown'}; expected {expected_kind}"))
        if not ok:
            out.status = "REVIEW_REQUIRED"
            out.reason = f"Net quantity is declared as {q['qty_kind'] if q else 'an unreadable value'}; the number of pieces is expected."
            out.format_failure = True
    return out


# --------------------------------------------------------------------------- format checks

@lru_cache(maxsize=1)
def _pin_directory(path: str) -> Optional[frozenset[str]]:
    p = BACKEND_DIR / path
    if not p.exists():
        return None
    with p.open(encoding="utf-8", newline="") as fh:
        return frozenset(row[0].strip() for row in csv.reader(fh) if row and row[0].strip().isdigit())


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", nz.match_key(text))


def _rows_around(ctx: EvalContext, row_index: Optional[int], window: int) -> list[Row]:
    if row_index is None:
        return []
    lo, hi = max(0, row_index - window), min(len(ctx.packet.rows) - 1, row_index + window)
    return ctx.packet.rows[lo:hi + 1]


def _run_format_check(name: str, spec: dict[str, Any], ctx: EvalContext, subject: Optional[ExtractedField]) -> tuple[Optional[bool], str]:
    pk = ctx.packet
    parsed = (subject.parsed or {}) if subject else {}
    if name == "numeric_value_present":
        q = parsed.get("quantity")
        return (q is not None and q.get("value") is not None), (f"value {q['value']}" if q else "no numeric value")
    if name == "standard_unit_present":
        q = parsed.get("quantity")
        if not q:
            return False, "no unit recognised"
        return (not q["non_si"]), f"unit '{q['unit_raw']}'" + (" is not an SI unit" if q["non_si"] else "")
    if name == "month_and_year_parseable":
        d = parsed.get("date")
        return (d is not None), (f"{d['month']:02d}/{d['year']}" if d else "month and year not readable")
    if name == "date_parseable_or_relative_period":
        for key in ("best_before", "use_by"):
            f = pk.get(key)
            if f and ((f.parsed or {}).get("date") or (f.parsed or {}).get("relative")):
                p = f.parsed
                return True, (f"{pretty(key)} {p['date']['month']:02d}/{p['date']['year']}" if p.get("date") else f"{pretty(key)} {p['relative']['raw']}")
        return False, "no date or period readable"
    if name == "amount_present":
        m = parsed.get("money")
        return (m is not None), (f"amount {m['amount']}" if m else "no amount next to MRP")
    if name == "indian_currency":
        context = parsed.get("context") or (subject.raw_text if subject else "")
        ok = nz.has_indian_currency(context, spec.get("patterns", ["rs", "₹", "inr"]))
        return ok, "Indian currency found" if ok else f"no Indian currency marker in '{context[:60]}'"
    if name == "inclusive_of_all_taxes":
        window = int(spec.get("window_lines", 2))
        rows = _rows_around(ctx, parsed.get("anchor_row"), window)
        text = " ".join(r.text for r in rows) if rows else (parsed.get("context") or (subject.raw_text if subject else ""))
        hay = _squash(text)
        ok = any(_squash(p) in hay for p in spec.get("patterns", []))
        return ok, "'inclusive of all taxes' found" if ok else f"not found within {window} line(s) of MRP"
    if name == "pin_code_present":
        text = nz.normalize_pin_spacing(str(subject.value)) if subject else ""
        pins = re.findall(spec.get("pattern", r"\b[1-9][0-9]{5}\b"), text)
        return bool(pins), (f"PIN {pins[0]}" if pins else "no PIN code")
    if name == "city_or_state_present":
        places = nz.find_city_or_state(str(subject.value)) if subject else []
        return bool(places), (f"place: {places[0].title()}" if places else "no Indian city or state recognised")
    if name == "pin_code_valid":
        directory = _pin_directory(spec.get("source", "data/pincodes.csv"))
        if directory is None:
            return None, "PIN directory not installed; check skipped"
        pins = nz.find_pin_codes(str(subject.value)) if subject else []
        if not pins:
            return None, "no PIN to validate"
        ok = pins[0] in directory
        return ok, f"PIN {pins[0]} {'found' if ok else 'not found'} in directory"
    raise ValueError(f"unknown format check '{name}'")


def _apply_format_checks(out: Outcome, rule: dict[str, Any], ctx: EvalContext, params: dict[str, Any],
                         subject: Optional[ExtractedField], label: str = "") -> list[tuple[Status, str]]:
    skip = set(ctx.overrides.get(rule["id"], {}).get("skip_format_checks", []))
    failures: list[tuple[Status, str]] = []
    for spec in params.get("format_checks", []):
        spec = {"check": spec} if isinstance(spec, str) else spec
        name = spec["check"]
        on_fail: Status = spec.get("on_fail", "REVIEW_REQUIRED")
        if name in skip:
            out.checks.append(CheckOutcome(check=name, passed=None, detail="skipped (relaxed by another applicable rule)"))
            continue
        passed, detail = _run_format_check(name, spec, ctx, subject)
        out.checks.append(CheckOutcome(check=f"{label}{name}", passed=passed, status_on_fail=on_fail, detail=detail))
        if passed is False:  # None means skipped (e.g. optional PIN directory not installed)
            failures.append((on_fail, spec.get("reason") or f"{pretty(name).capitalize()}: {detail}."))
    return failures


def presence_with_format(rule: dict[str, Any], ctx: EvalContext, params: dict[str, Any]) -> Outcome:
    if "applies_to_subfields" in params:
        return _address_format(rule, ctx, params)
    out = presence(rule, ctx, params)
    if out.status != "DETECTED":
        return out
    subject = out.fields[0] if out.fields else None
    if params["subfields"][0] in ("best_before", "use_by"):
        subject = next((ctx.packet.fields[s] for s in params["subfields"] if ctx.packet.get(s)), subject)
    failures = _apply_format_checks(out, rule, ctx, params, subject)

    if params.get("consistency_check"):
        mp, nq = ctx.packet.get("multipack_declaration"), ctx.packet.get("net_quantity")
        q = (nq.parsed or {}).get("quantity") if nq else None
        if mp and q and mp.parsed.get("total_base"):
            total, declared = mp.parsed["total_base"], q["base_value"]
            ok = math.isclose(total, declared, rel_tol=0.01)
            status = params.get("on_inconsistent", "REVIEW_REQUIRED")
            out.checks.append(CheckOutcome(check="count_x_each_equals_total", passed=ok, status_on_fail=status,
                                           detail=f"{mp.parsed['count']} x {mp.parsed['each_value']} {mp.parsed['each_unit']} = {total:g} vs net {declared:g}"))
            if not ok:
                failures.append((status, f"Supplementary declaration {mp.value} does not add up to the net quantity {q['raw']}."))

    if failures:
        out.status = worst([s for s, _ in failures])
        out.reason = " ".join(r for _, r in failures)
        out.format_failure = True
    else:
        value = _value_str(subject) if subject else ""
        out.reason = f"Found '{value}'; format checks passed." if value else out.reason
    return out


def _address_format(rule: dict[str, Any], ctx: EvalContext, params: dict[str, Any]) -> Outcome:
    present = [s for s in params["applies_to_subfields"] if ctx.packet.get(s)]
    if not present:
        return Outcome("MISSING", "No manufacturer, packer or importer address found.")
    out = _found(ctx, present, "DETECTED", "")
    failures: list[tuple[Status, str]] = []
    for s in present:
        for status, reason in _apply_format_checks(out, rule, ctx, params, ctx.packet.fields[s], label=f"{s}: "):
            failures.append((status, f"{pretty(s).capitalize()}: {reason}"))
    if failures:
        out.status = worst([s for s, _ in failures])
        out.reason = " ".join(r for _, r in failures)
        if params.get("shorter_address_note"):
            out.reason += " (A shorter address registered under Rule 28 may be lawful.)"
        out.format_failure = True
    else:
        out.reason = f"Complete address found for {', '.join(map(pretty, present))} (PIN and city/state present)."
    return out


# --------------------------------------------------------------------------- numeric (unit sale price)

_PER_UNIT_DIVISOR = {"g": 1.0, "kg": 1000.0, "ml": 1.0, "L": 1000.0, "cm": 1.0, "m": 100.0, "unit": 1.0}


def numeric_check(rule: dict[str, Any], ctx: EvalContext, params: dict[str, Any]) -> Outcome:
    pk = ctx.packet
    nq, mrp, usp = pk.get("net_quantity"), pk.get("mrp"), pk.get("unit_sale_price")
    q = (nq.parsed or {}).get("quantity") if nq else None

    expected: list[str] = []
    boundary = False
    if q:
        kind, base = q["qty_kind"], q["base_value"]
        for e in params.get("expected_per_unit", []):
            if e["qty_kind"] != kind:
                continue
            if "if_base_lt" in e and base < e["if_base_lt"]:
                expected.append(e["per"])
            elif "if_base_gt" in e and base > e["if_base_gt"]:
                expected.append(e["per"])
            elif "if_base_lt" not in e and "if_base_gt" not in e:
                expected.append(e["per"])
        if not expected:  # exactly 1 kg / 1 L / 1 m: either unit is acceptable (boundary_note)
            boundary = True
            expected = [e["per"] for e in params.get("expected_per_unit", []) if e["qty_kind"] == kind]

    if usp is None:
        if boundary:
            return Outcome("REVIEW_REQUIRED", "Unit sale price not found; net quantity is exactly at the 1 kg / 1 L / 1 m boundary. "
                           + params.get("boundary_note", ""))
        return Outcome("MISSING", "Unit sale price not found.")

    out = _found(ctx, ["unit_sale_price"], "DETECTED", "")
    p = usp.parsed or {}
    per_unit, per_qty = p.get("per_unit"), p.get("per_qty", 1.0)
    if not q or not mrp or not (mrp.parsed or {}).get("money"):
        out.status = "REVIEW_REQUIRED"
        out.reason = f"Unit sale price '{usp.value}' found, but MRP or net quantity is unreadable, so it cannot be verified."
        return out

    ok_unit = per_unit in expected and per_qty == 1.0
    out.checks.append(CheckOutcome(check="per_unit", passed=ok_unit, status_on_fail=params.get("on_wrong_per_unit", "REVIEW_REQUIRED"),
                                   detail=f"declared per {per_qty:g} {per_unit}; expected per {' or '.join(expected)}"))
    if not ok_unit:
        out.status = params.get("on_wrong_per_unit", "REVIEW_REQUIRED")
        out.reason = f"Unit sale price is per {per_qty:g} {per_unit}; Rule 6(11) expects per {' or '.join(expected)}."
        out.format_failure = True
        return out

    amount = mrp.parsed["money"]["amount"]
    qty_in_unit = q["base_value"] / _PER_UNIT_DIVISOR.get(per_unit, 1.0)
    expected_usp = round(amount / qty_in_unit, 2) if qty_in_unit else None
    tol = float(params.get("tolerance", 0.01))
    ok = expected_usp is not None and abs(p["amount"] - expected_usp) <= tol + 1e-9
    out.checks.append(CheckOutcome(check="computation", passed=ok, status_on_fail=params.get("on_mismatch", "REVIEW_REQUIRED"),
                                   detail=f"MRP {amount:g} / {qty_in_unit:g} {per_unit} = {expected_usp}; declared {p['amount']}"))
    if not ok:
        out.status = params.get("on_mismatch", "REVIEW_REQUIRED")
        out.reason = f"Declared unit sale price {p['amount']} per {per_unit} differs from MRP/quantity = {expected_usp}."
        out.format_failure = True
    else:
        out.reason = f"Unit sale price {p['amount']} per {per_unit} matches MRP {amount:g} / {qty_in_unit:g} {per_unit}."
    return out


# --------------------------------------------------------------------------- keyword absence

def _net_qty_context(ctx: EvalContext, window: int) -> tuple[Optional[list[Row]], Optional[ExtractedField]]:
    nq = ctx.packet.get("net_quantity")
    if not nq:
        return None, None
    anchor_row = (nq.parsed or {}).get("anchor_row")
    rows = _rows_around(ctx, anchor_row, window)
    if not rows:
        rows = [Row(index=-1, text=str(nq.raw_text or nq.value), line_indices=nq.line_indices, bbox=nq.bbox or [0, 0, 0, 0],
                    confidence=nq.confidence, height=0)]
    return rows, nq


def _word_regex(pattern: str) -> str:
    left = r"(?<![a-z])" if pattern[:1].isalpha() else ""
    right = r"(?![a-z])" if pattern[-1:].isalpha() or pattern.endswith(".") else ""
    return f"{left}(?:{pattern}){right}"


def keyword_absence(rule: dict[str, Any], ctx: EvalContext, params: dict[str, Any]) -> Outcome:
    if params.get("search_in") == "net_quantity_context":
        rows, nq = _net_qty_context(ctx, int(params.get("window_lines", 1)))
        if rows is None:
            return Outcome("REVIEW_REQUIRED", "Net quantity declaration not found (see R6_1_c), so its wording cannot be checked.")
        fields = [nq] if nq else []
    else:
        rows, fields = ctx.packet.rows, []
    patterns = params.get("forbidden_patterns") or params.get("flag_patterns") or []
    hits: list[tuple[str, Row]] = []
    for row in rows:
        text = nz.match_key(row.text)
        for ex in params.get("exclude_contexts", []):
            text = text.replace(ex.lower(), " ")
        for pat in patterns:
            if re.search(_word_regex(pat), text, re.IGNORECASE):
                hits.append((pat.replace("\\", ""), row))
    if hits:
        words = ", ".join(dict.fromkeys(f"'{w}'" for w, _ in hits))
        return Outcome(params.get("on_found", "REVIEW_REQUIRED"), f"Found {words} in: \"{hits[0][1].text}\".",
                       found_value=[w for w, _ in hits], evidence=[evidence_of_row(r) for _, r in hits], fields=fields)
    where = "the net quantity declaration" if params.get("search_in") == "net_quantity_context" else "the label text"
    return Outcome(params.get("on_absent", "DETECTED"), f"No prohibited wording found in {where}.", fields=fields)


# --------------------------------------------------------------------------- unit checks

def _declared_quantity(ctx: EvalContext) -> tuple[Optional[dict[str, Any]], Optional[ExtractedField]]:
    nq = ctx.packet.get("net_quantity")
    return ((nq.parsed or {}).get("quantity") if nq else None), nq


def unit_check(rule: dict[str, Any], ctx: EvalContext, params: dict[str, Any]) -> Outcome:
    q, nq = _declared_quantity(ctx)
    if "form_to_qty_kind" in params:
        return _unit_form(ctx, params, q, nq)
    if q is None:
        return Outcome("REVIEW_REQUIRED", "Net quantity not read (see R6_1_c), so its units cannot be checked.")
    if "unit_rules" in params:
        return _unit_magnitude(params, q, nq)
    return _unit_si(ctx, params, q, nq)


def _unit_form(ctx: EvalContext, params: dict[str, Any], q: Optional[dict[str, Any]], nq: Optional[ExtractedField]) -> Outcome:
    fourth = ctx.facts.get("is_fourth_schedule_item")
    if fourth is True:
        item = vocab.match_fourth_schedule(product_name_text(ctx.packet))
        entry = next((i for i in ctx.ruleset.reference_tables["fourth_schedule"]["items"] if i["commodity"] == item), None)
        if entry is None:
            return Outcome(params.get("on_mismatch", "REVIEW_REQUIRED"),
                           "Fourth Schedule commodity: confirm the permitted unit against the schedule.")
        allowed = sorted({k for d in entry["declare_in"] for k in vocab.DECLARE_IN_TO_KIND.get(d, [])})
        source = f"Fourth Schedule ({entry['commodity']})"
    else:
        form = ctx.facts.get("physical_form", UNKNOWN)
        if form in (None, UNKNOWN):
            return Outcome(params.get("on_fact_unknown", "REVIEW_REQUIRED"),
                           "Confirm physical_form (solid, liquid, ...) to check the unit type.", unknown_facts=["physical_form"])
        allowed = [params["form_to_qty_kind"][form]]
        source = f"physical form '{form}'"
    if q is None:
        return Outcome("REVIEW_REQUIRED", "Net quantity not read (see R6_1_c), so the unit type cannot be checked.")
    out = Outcome("DETECTED", "", found_value=q["raw"], evidence=[evidence_of("net_quantity", nq)], fields=[nq])
    ok = q["qty_kind"] in allowed
    out.checks.append(CheckOutcome(check="qty_kind", passed=ok, status_on_fail=params.get("on_mismatch", "REVIEW_REQUIRED"),
                                   detail=f"declared {q['qty_kind']}; {source} requires {' or '.join(allowed)}"))
    if ok:
        out.reason = f"Quantity declared in {q['qty_kind']} units, as required for {source}."
    else:
        out.status = params.get("on_mismatch", "REVIEW_REQUIRED")
        out.reason = f"Quantity declared in {q['qty_kind']} units, but {source} requires {' or '.join(allowed)}."
        out.format_failure = True
    return out


def _unit_magnitude(params: dict[str, Any], q: dict[str, Any], nq: ExtractedField) -> Outcome:
    kind, base, unit = q["qty_kind"], q["base_value"], q["unit"]
    entries = [e for e in params["unit_rules"] if e["qty_kind"] == kind]
    if not entries:
        return Outcome("NOT_APPLICABLE", f"No magnitude-based unit rule for quantities declared by {kind}.")
    entry = None
    for e in entries:
        if ("base_lt" in e and base < e["base_lt"]) or ("base_eq" in e and math.isclose(base, e["base_eq"])) or (
                "base_gt" in e and base > e["base_gt"]):
            entry = e
            break
    out = Outcome("DETECTED", "", found_value=q["raw"], evidence=[evidence_of("net_quantity", nq)], fields=[nq])
    if entry is None:
        return out
    allowed = [u.lower() for u in entry["allowed_units"]]
    first_unit = (q.get("parts") or [{"unit": unit}])[0]["unit"]
    ok = first_unit.lower() in allowed
    out.checks.append(CheckOutcome(check="unit_for_magnitude", passed=ok, status_on_fail=params.get("on_mismatch", "REVIEW_REQUIRED"),
                                   detail=f"{q['raw']} ({base:g} base units); allowed {', '.join(entry['allowed_units'])}"))
    if ok:
        out.reason = f"'{q['raw']}' uses a permitted unit ({', '.join(entry['allowed_units'])})."
    else:
        out.status = params.get("on_mismatch", "REVIEW_REQUIRED")
        out.reason = f"'{q['raw']}' should be expressed in {' or '.join(entry['allowed_units'])} (Rule 13(2)/(3))."
        out.format_failure = True
    return out


def _unit_si(ctx: EvalContext, params: dict[str, Any], q: dict[str, Any], nq: ExtractedField) -> Outcome:
    anchor_row = (nq.parsed or {}).get("anchor_row")
    rows = _rows_around(ctx, anchor_row, 0) or []
    context = " ".join(r.text for r in rows) or str(nq.raw_text)
    out = Outcome("DETECTED", "", found_value=q["raw"], evidence=[evidence_of("net_quantity", nq)], fields=[nq])
    non_si = nz.find_non_si_units(context, params.get("non_si_units_flag", []))
    out.checks.append(CheckOutcome(check="si_units_only", passed=not non_si, status_on_fail=params.get("on_fail", "REVIEW_REQUIRED"),
                                   detail=f"non-SI units: {', '.join(non_si)}" if non_si else "SI units only"))
    reasons = []
    if non_si:
        reasons.append(f"Non-SI unit(s) {', '.join(non_si)} in the quantity declaration. " + params.get("non_si_note", ""))
    if q["qty_kind"] == "number":
        words = [w.lower().rstrip(".") for w in params.get("number_words", [])]
        raw_unit = str(q.get("unit_raw", "")).lower().rstrip(".")
        ok = raw_unit in words or nz.canonical_unit(raw_unit) is not None
        out.checks.append(CheckOutcome(check="number_word", passed=ok, status_on_fail=params.get("on_fail", "REVIEW_REQUIRED"),
                                       detail=f"count word '{q.get('unit_raw')}'"))
        if not ok:
            reasons.append("Items sold by number must state the number with a word such as unit, piece, pair or set.")
    if reasons:
        out.status = params.get("on_fail", "REVIEW_REQUIRED")
        out.reason = " ".join(reasons).strip()
        out.format_failure = True
    else:
        out.reason = f"'{q['raw']}' uses SI units."
    return out


VALIDATORS: dict[str, Callable[[dict[str, Any], EvalContext, dict[str, Any]], Outcome]] = {
    "presence": presence,
    "presence_with_format": presence_with_format,
    "numeric_check": numeric_check,
    "keyword_absence": keyword_absence,
    "unit_check": unit_check,
}


# --------------------------------------------------------------------------- visual / manual evidence

def _instruction(rule: dict[str, Any]) -> str:
    """User-facing review instruction: the rule's own instruction, else its requirement (+ hint)."""
    params = rule["check_params"]
    text = params.get("instruction") or f"Confirm: {rule['requirement']}"
    if params.get("hint"):
        text += f" Hint: {params['hint']}"
    return text


def _field_row(ctx: EvalContext, name: str) -> Optional[Row]:
    f = ctx.packet.get(name)
    if not f or not f.line_indices:
        return None
    return next((r for r in ctx.packet.rows if set(r.line_indices) & set(f.line_indices)), None)


def _font_height(rule: dict[str, Any], ctx: EvalContext) -> tuple[str, list[str], list[CheckOutcome]]:
    area = ctx.facts.get("pdp_area_cm2", UNKNOWN)
    if area in (None, UNKNOWN):
        return "Confirm pdp_area_cm2 (size of the principal display panel) to estimate letter height against Table-I.", ["pdp_area_cm2"], []
    table = ctx.ruleset.reference_tables[rule["check_params"].get("reference_table", "rule7_table_I")]["rows"]
    row = next(r for r in table if area > r["pdp_area_cm2_gt"] and (r["pdp_area_cm2_lte"] is None or area <= r["pdp_area_cm2_lte"]))
    minimum = row["min_height_mm_normal"]
    w, h = ctx.quality.width or 0, ctx.quality.height or 0
    if not (w and h):
        return f"Table-I minimum for {area:g} cm² is {minimum} mm; image size unknown, so text height was not estimated.", [], []
    mm_per_px = math.sqrt(area * 100.0 / (w * h))  # assumes the photo frames the PDP
    checks, parts = [], []
    for name in ("net_quantity", "mrp"):
        r = _field_row(ctx, name)
        if r is None:
            continue
        est = r.height * CAP_HEIGHT_OF_BOX * mm_per_px
        checks.append(CheckOutcome(check=f"{name}_height", passed=est >= minimum, status_on_fail="REVIEW_REQUIRED",
                                   detail=f"~{est:.1f} mm vs minimum {minimum} mm"))
        parts.append(f"{pretty(name)} ~{est:.1f} mm")
    est_text = "; ".join(parts) if parts else "no MRP/net quantity text to measure"
    return (f"Table-I minimum for a PDP of {area:g} cm² is {minimum} mm (blown/moulded: {row['min_height_mm_blown_formed_moulded']} mm). "
            f"Estimated numeral height, assuming the photo shows the whole PDP: {est_text}."), [], checks


def _clear_space(ctx: EvalContext) -> tuple[str, list[CheckOutcome]]:
    r = _field_row(ctx, "net_quantity")
    if r is None:
        return "Net quantity not located, so clear space could not be measured.", []
    h = max(r.height, 1.0)
    others = [x for x in ctx.packet.rows if x.index != r.index]
    above = min((r.bbox[1] - x.bbox[3] for x in others if x.bbox[3] <= r.bbox[1] + 1), default=None)
    below = min((x.bbox[1] - r.bbox[3] for x in others if x.bbox[1] >= r.bbox[3] - 1), default=None)
    same_row = [ln for ln in ctx.packet.lines if ln.index in r.line_indices]
    nq = ctx.packet.fields["net_quantity"]
    own = [ln for ln in same_row if ln.index in nq.line_indices]
    rest = [ln for ln in same_row if ln.index not in nq.line_indices]
    left = right = None
    if own and rest:
        x0, x1 = min(ln.bbox[0] for ln in own), max(ln.bbox[2] for ln in own)
        left = min((x0 - ln.bbox[2] for ln in rest if ln.bbox[2] <= x0), default=None)
        right = min((ln.bbox[0] - x1 for ln in rest if ln.bbox[0] >= x1), default=None)
    checks = []
    desc = []
    for label, gap, need in (("above", above, 1.0), ("below", below, 1.0), ("left", left, 2.0), ("right", right, 2.0)):
        if gap is None:
            desc.append(f"{label}: clear")
            continue
        ratio = gap / h
        checks.append(CheckOutcome(check=f"clear_{label}", passed=ratio >= need, status_on_fail="REVIEW_REQUIRED",
                                   detail=f"{ratio:.1f}x numeral height (needs {need:g}x)"))
        desc.append(f"{label}: {ratio:.1f}x (needs {need:g}x)")
    return "Clear space around the net quantity, measured from OCR boxes: " + ", ".join(desc) + ".", checks


def manual_finding(rule: dict[str, Any], ctx: EvalContext) -> tuple[str, list[str], list[CheckOutcome], list[Evidence]]:
    """Reason text, unknown facts, measurements and evidence for rules that always need human review."""
    params = rule["check_params"]
    base = _instruction(rule)
    fld = rule["field"]
    evidence: list[Evidence] = []
    if fld == "veg_nonveg_dot":
        dots = ctx.visual.colour_dots
        if dots:
            d = dots[0]
            meaning = params.get("colours", {}).get(d.colour, "")
            where = "at the top of the label" if d.in_top_region else "not at the top of the label"
            evidence.append(Evidence(subfield="colour_dot", text=f"{d.colour} dot", bbox=d.bbox, confidence=d.score, source="visual"))
            return f"Detector candidate: {d.colour} dot {where} ({meaning}). Confirm the symbol visually.", [], [], evidence
        return "No coloured dot candidate detected at the top of the label. Confirm visually.", [], [], evidence
    if fld == "font_height":
        text, unknown, checks = _font_height(rule, ctx)
        return text, unknown, checks, evidence
    if fld == "pdp_placement":
        text, checks = _clear_space(ctx)
        return f"{text} Confirm that all declarations are on the principal display panel.", [], checks, evidence
    if fld == "legibility":
        low = [(n, f.confidence) for n, f in ctx.packet.fields.items()
               if f.source in ("anchor", "pattern", "presumed") and f.confidence < ctx.threshold]
        if low and ctx.quality.quality == "good":
            listed = ", ".join(f"{pretty(n)} ({c:.2f})" for n, c in low[:6])
            return f"Low OCR confidence on a good-quality image may indicate poor legibility: {listed}. {base}", [], [], evidence
        return f"No low-confidence declaration text found. {base}", [], [], evidence
    if fld == "contrast":
        parts, checks = [], []
        for name in ("mrp", "net_quantity"):
            ratio = ctx.visual.contrast.get(name)
            if ratio is None:
                continue
            checks.append(CheckOutcome(check=f"{name}_contrast", passed=ratio >= LOW_CONTRAST_RATIO, status_on_fail="REVIEW_REQUIRED",
                                       detail=f"{ratio:.1f}:1"))
            parts.append(f"{pretty(name)} {ratio:.1f}:1{' (low)' if ratio < LOW_CONTRAST_RATIO else ''}")
        measured = ("Measured text/background contrast: " + ", ".join(parts) + ".") if parts else "Contrast not measured."
        return f"{measured} Confirm the numerals contrast conspicuously with the background.", [], checks, evidence
    return base, [], [], evidence
