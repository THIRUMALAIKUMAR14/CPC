"""Label Correction Assistant: Deterministic guidance generator grounded in Legal Metrology rules."""
from __future__ import annotations

from typing import Any, Optional
from app.schemas import RuleResult, Status

FIELD_DISPLAY_NAMES = {
    "manufacturer_name": "Name and Address of Manufacturer / Packer / Importer",
    "generic_name": "Generic or Common Name of Commodity",
    "net_quantity": "Net Quantity Declaration",
    "mrp": "Maximum Retail Price (MRP inclusive of all taxes)",
    "manufacture_date": "Month and Year of Manufacture / Packing",
    "expiry_date": "Best Before / Expiry / Use-by Date",
    "consumer_care": "Consumer Care Helpline and Contact Details",
    "country_of_origin": "Country of Origin (for Imported Goods)",
    "unit_sale_price": "Unit Sale Price (USP)",
    "sizes_dimensions": "Dimensions / Sizes of Commodity",
    "standard_condition": "Standard Packing Sizes (Second Schedule)",
    "numeral_height": "Numeral and Letter Height (Rule 9 Table-I)",
}


def generate_correction_guidance(rule_results: list[RuleResult], packet_fields: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    """Generate structured, deterministic correction recommendations for all applicable rules."""
    guidance_list = []
    packet_fields = packet_fields or {}

    for r in rule_results:
        # Only applicable requirements need correction assistance
        if r.status == "NOT_APPLICABLE":
            continue

        field_name = r.field or "declaration"
        field_display = FIELD_DISPLAY_NAMES.get(field_name, field_name.replace("_", " ").title())

        # Detected text from rule or extracted fields
        detected_val = r.found_value or r.detected_value
        if not detected_val and field_name in packet_fields:
            detected_val = packet_fields[field_name].get("value")

        detected_str = str(detected_val) if detected_val not in (None, "", [], {}) else None

        # Build deterministic explanation and suggested action
        if r.status == "MISSING":
            explanation = (
                f"No matching {field_display.lower()} was detected in the uploaded images."
            )
            suggested_action = (
                f"Verify whether the complete {field_display.lower()} is physically printed on the package label. "
                f"If present on another panel or side, upload a clear photo of that panel. "
                f"If physically absent, incorporate this declaration in compliance with Rule {r.sub_rule}."
            )
            priority = "high"
        elif r.status == "OCR_UNCERTAIN":
            explanation = (
                f"Text relating to {field_display.lower()} was sighted, but optical character recognition confidence is low."
            )
            suggested_action = (
                f"Retake a sharp, well-illuminated close-up photo of the {field_display.lower()} panel without glare or blur, "
                f"then run the screening again to confirm compliance."
            )
            priority = "medium"
        elif r.status == "REVIEW_REQUIRED":
            detected_snippet = f" ('{detected_str}')" if detected_str else ""
            explanation = (
                f"The detected declaration{detected_snippet} requires review against Rule {r.sub_rule} specific requirements: {r.reason}"
            )
            suggested_action = (
                f"Review the detected text against the statutory provisions of Rule {r.sub_rule} "
                f"(e.g., standard abbreviations, mandatory prefixes such as 'Mfg Date' or 'Inclusive of all taxes', or Table-I numeral heights)."
            )
            priority = "medium"
        else:  # DETECTED
            detected_snippet = f" ('{detected_str}')" if detected_str else ""
            explanation = (
                f"The declaration{detected_snippet} was detected and conforms to basic statutory format checks."
            )
            suggested_action = (
                f"Cross-verify the detected values against your approved technical artwork and manufacturing master records."
            )
            priority = "low"

        evidence_snippets = []
        if r.evidence:
            for ev in r.evidence:
                txt = getattr(ev, "text", "") or (ev.get("text") if isinstance(ev, dict) else "")
                if txt:
                    evidence_snippets.append(txt)

        guidance_list.append({
            "rule_id": r.rule_id,
            "rule_no": r.rule_no,
            "sub_rule": r.sub_rule,
            "chapter": r.chapter,
            "title": r.title,
            "field": field_name,
            "field_display": field_display,
            "status": r.status,
            "severity": r.severity,
            "detected_value": detected_str,
            "evidence_snippet": evidence_snippets[0] if evidence_snippets else None,
            "reason": r.reason,
            "explanation": explanation,
            "suggested_action": suggested_action,
            "priority": priority,
            "source_page": r.source_page,
            "has_evidence": bool(r.evidence),
            "reviewed": False,
            "user_notes": None,
        })

    # Sort so MISSING comes first, followed by REVIEW_REQUIRED, OCR_UNCERTAIN, and DETECTED
    status_order = {"MISSING": 0, "REVIEW_REQUIRED": 1, "OCR_UNCERTAIN": 2, "DETECTED": 3}
    guidance_list.sort(key=lambda x: status_order.get(x["status"], 99))
    return guidance_list
