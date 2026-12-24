"""Build the fact set the rule conditions are evaluated against.

Precedence: user > auto (inferred from the packet) > assumed > default (rules.json) > unknown.
'assumed' facts are situational booleans a label image cannot show (e-commerce sale, returnable
bottle, outer wrapper, ...). They are set to false so they do not flood the result with 'confirm'
items, and are always listed in the report so the user can correct them.
"""
from __future__ import annotations

from typing import Any, Optional

from app.extraction import vocab
from app.normalizers import mentions_india
from app.rules_loader import RuleSet
from app.schemas import UNKNOWN, FactsResult, Packet

ASSUMED_FALSE = (
    "is_promotional_group",
    "made_outside_india_packed_in_india",
    "is_gm_food",
    "sizes_relevant",
    "dimension_weight_price_related",
    "lpg_price_under_apm",
    "is_essential_commodity_price_notified",
    "sold_via_ecommerce",
    "is_returnable_refill_bottle",
    "has_outer_wrapper",
    "sticker_detected",
)
ASSUMED_NOTE = "Assumed false: not determinable from the label image. Change it if this does not hold."


class FactValidationError(ValueError):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("; ".join(errors))


def coerce_user_facts(ruleset: RuleSet, user_facts: dict[str, Any]) -> dict[str, Any]:
    """Validate and coerce user-supplied facts against rules.json fact_definitions."""
    defs = ruleset.fact_definitions
    out: dict[str, Any] = {}
    errors: list[str] = []
    for name, value in (user_facts or {}).items():
        if name not in defs:
            errors.append(f"unknown fact '{name}'")
            continue
        if value is None or value == "" or value == UNKNOWN:
            out[name] = UNKNOWN
            continue
        ftype = defs[name]["type"]
        if ftype == "enum":
            if value not in defs[name]["values"]:
                errors.append(f"fact '{name}': {value!r} is not one of {defs[name]['values']}")
                continue
            out[name] = value
        elif ftype == "boolean":
            if isinstance(value, bool):
                out[name] = value
            elif isinstance(value, str) and value.lower() in ("true", "yes", "1"):
                out[name] = True
            elif isinstance(value, str) and value.lower() in ("false", "no", "0"):
                out[name] = False
            else:
                errors.append(f"fact '{name}': expected boolean, got {value!r}")
        else:  # number
            try:
                if isinstance(value, bool):
                    raise ValueError
                out[name] = float(value)
            except (TypeError, ValueError):
                errors.append(f"fact '{name}': expected number, got {value!r}")
    if errors:
        raise FactValidationError(errors)
    return out


def _evidence_note(signal: Any, what: str) -> str:
    where = f" (photo {signal['image_index'] + 1})" if isinstance(signal, dict) else ""
    text = signal["row_text"] if isinstance(signal, dict) else ""
    return f"{what}: '{text}'{where}." if text else f"{what}."


def _auto_facts(ruleset: RuleSet, packet: Packet) -> tuple[dict[str, Any], dict[str, str], dict[str, Any]]:
    auto: dict[str, Any] = {}
    notes: dict[str, str] = {}
    sig = packet.signals

    # package type: retail unless the label says otherwise in so many words
    if sig.get("wholesale"):
        auto["package_type"] = "wholesale"
        notes["package_type"] = _evidence_note(sig["wholesale"], "Wholesale wording printed on the label")
    elif sig.get("export"):
        auto["package_type"] = "export"
        notes["package_type"] = _evidence_note(sig["export"], "Export-only wording printed on the label")
    else:
        notes["package_type"] = "Retail (default): no explicit wholesale or export-only wording found."

    # commodity category: weighted signals + product nouns, with a confidence; close calls stay unknown
    cls = vocab.classify_weighted(sig.get("classifier_texts", []))
    shown = ", ".join(dict.fromkeys(e["text"] for e in cls["evidence"] if e["category"] == cls.get("top")))[:160]
    if cls["category"]:
        auto["commodity_category"] = cls["category"]
        notes["commodity_category"] = (f"Detected {cls['category'].replace('_', ' ')} "
                                       f"(confidence {cls['confidence']:.0%}) from: {shown}.")
    elif cls["scores"]:
        top2 = list(cls["scores"].items())[:2]
        notes["commodity_category"] = ("Unclear: " + " vs ".join(f"{k.replace('_', ' ')} {v:g}" for k, v in top2)
                                       + "; please confirm the category.")

    # quantity facts
    nq = packet.get("net_quantity")
    q = (nq.parsed or {}).get("quantity") if nq else None
    if q:
        auto["qty_kind"] = q["qty_kind"]
        auto["net_qty_base_value"] = q["base_value"]
        notes["net_qty_base_value"] = f"From '{q['raw']}'."
        if q["qty_kind"] in ("mass", "volume"):
            auto["package_capacity_cc"] = q["base_value"]
            notes["package_capacity_cc"] = "Estimated from net quantity (1 g or 1 ml taken as 1 cc)."
        base = q["base_value"]
        auto["rsp_equals_unit_sale_price"] = (q["qty_kind"] == "number" and base == 1) or (
            q["qty_kind"] in ("mass", "volume") and base == 1)

    # imported
    country = packet.get("country_of_origin")
    foreign = bool(country and not (country.parsed or {}).get("is_india", False))
    if packet.get("importer_name") or packet.get("importer_address") or foreign:
        auto["is_imported"] = True
        notes["is_imported"] = "Importer declaration or non-Indian country of origin found."
    else:
        auto["is_imported"] = False
        notes["is_imported"] = "No importer or foreign country of origin found."

    if auto["is_imported"] and packet.get("packer_address") and mentions_india(packet.fields["packer_address"].value):
        auto["made_outside_india_packed_in_india"] = True
        notes["made_outside_india_packed_in_india"] = "Imported product with an Indian packer address."
    elif not auto["is_imported"]:
        auto["made_outside_india_packed_in_india"] = False

    # separate packer
    mfr, pkr = packet.get("manufacturer_name"), packet.get("packer_name")
    auto["separate_packer_declared"] = bool(pkr and (not mfr or str(pkr.value).lower() != str(mfr.value).lower()))

    auto["is_multi_product"] = bool(sig.get("multi_product"))
    auto["is_multi_component"] = bool(sig.get("multi_component"))
    auto["is_multipack_same_commodity"] = bool(packet.get("multipack_declaration") or sig.get("pack_of"))
    auto["not_for_retail_sale"] = bool(sig.get("not_for_retail_sale"))
    if sig.get("promotional"):
        auto["is_promotional_group"] = True
    if sig.get("returnable_bottle"):
        auto["is_returnable_refill_bottle"] = True
    if packet.get("gm_marking") or sig.get("gm_text"):
        auto["is_gm_food"] = True
        notes["is_gm_food"] = "'GM' marking or 'genetically modified' found."

    # shelf-life relevance
    category = cls["category"]
    # an expiry label counts even if its date was unreadable
    has_expiry = "best_before" in packet.fields or "use_by" in packet.fields
    if category == "food" or has_expiry:
        auto["may_become_unfit_for_human_consumption"] = True
        notes["may_become_unfit_for_human_consumption"] = "Food product or best-before/expiry declaration found."
    elif category is not None:
        auto["may_become_unfit_for_human_consumption"] = False

    if category in ("textile", "sheets", "container_type") or packet.get("dimensions"):
        auto["sizes_relevant"] = True

    # schedules
    name_text = product_name_text(packet)
    third, term = vocab.is_third_schedule(name_text)
    auto["is_third_schedule_item"] = third
    if third:
        notes["is_third_schedule_item"] = f"Third Schedule commodity '{term}'."
    fourth = vocab.match_fourth_schedule(name_text)
    auto["is_fourth_schedule_item"] = bool(fourth)
    if fourth:
        notes["is_fourth_schedule_item"] = f"Fourth Schedule: {fourth}."
    return auto, notes, cls


def product_name_text(packet: Packet) -> str:
    return " ".join(str(f.value) for k in ("generic_name", "product_name") if (f := packet.get(k)))


def build_facts(ruleset: RuleSet, packet: Packet, user_facts: Optional[dict[str, Any]] = None) -> FactsResult:
    defs = ruleset.fact_definitions
    user = coerce_user_facts(ruleset, user_facts or {})

    facts: dict[str, Any] = {}
    sources: dict[str, str] = {}
    notes: dict[str, str] = {}
    for name, fdef in defs.items():
        if "default" in fdef and fdef["default"] != UNKNOWN:
            facts[name], sources[name] = fdef["default"], "default"
        else:
            facts[name], sources[name] = UNKNOWN, "unknown"
    for name in ASSUMED_FALSE:
        if name in defs:
            facts[name], sources[name], notes[name] = False, "assumed", ASSUMED_NOTE

    auto, auto_notes, classification = _auto_facts(ruleset, packet)
    for name, value in auto.items():
        if name in defs and value is not None:
            facts[name], sources[name] = value, "auto"
            if name in auto_notes:
                notes[name] = auto_notes[name]
            else:
                notes.pop(name, None)
    for name, note in auto_notes.items():
        notes.setdefault(name, note)

    for name, value in user.items():
        facts[name], sources[name] = value, ("unknown" if value == UNKNOWN else "user")
        detected = notes.get(name)
        notes[name] = "Set by you (overrides detection)." + (f" Detection said: {detected}" if detected else "")
    return FactsResult(facts=facts, sources=sources, notes=notes, classification=classification)
