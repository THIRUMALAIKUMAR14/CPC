"""Screening confidence (Part C): how reliable the result is, NOT how compliant the packet is.

overall = 0.20 image_quality + 0.30 ocr_clarity + 0.30 extraction + 0.20 decisiveness   (0-100)
  image_quality  per photo from blur, brightness, glare and text height; average over photos that contain text
  ocr_clarity    length-weighted mean OCR confidence of the lines used as evidence (fallback: all lines)
  extraction     mean calibrated field confidence of the fields read by applicable automatic rules
                 (field confidence = min(OCR confidence, candidate score); a missing field counts as 0 only when
                 the photos were good, an unreadable one as 0.3)
  decisiveness   share of applicable automatic rules that ended DETECTED or MISSING
Bands: High >= 80, Medium 60-79, Low < 60. When an exemption makes every rule not applicable, the score is the
category classifier's confidence ("Exemption decided by category; confirm category").
"""
from __future__ import annotations

import math
from statistics import mean, median
from typing import Any, Optional

from app.rules_loader import NON_AUTOMATIC_TYPES, RuleSet
from app.schemas import ConfidenceInfo, EngineOutput, FactsResult, ImageEntry, ImageQuality, OcrLine, Packet, RuleResult

WEIGHTS = {"image_quality": 0.20, "ocr_clarity": 0.30, "extraction": 0.30, "decisiveness": 0.20}
UNREADABLE_FIELD = 0.3
LABELS = {
    "image_quality": "photo quality",
    "ocr_clarity": "OCR clarity",
    "extraction": "declarations found clearly",
    "decisiveness": "clear-cut rule outcomes",
}


def field_confidence(f) -> float:
    """Calibrated confidence of one field: never above its OCR confidence."""
    if f.state == "uncertain":
        return UNREADABLE_FIELD
    return round(min(f.confidence, f.score if f.score is not None else f.confidence), 4)


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def image_quality_score(q: ImageQuality, text_height_px: Optional[float]) -> int:
    """0-100 from blur (log scale), brightness, glare and text height."""
    blur = _clamp((math.log10(max(q.blur_score, 1.0)) - math.log10(30)) / (math.log10(300) - math.log10(30)))
    if q.mean_ocr_confidence is not None and q.mean_ocr_confidence >= 0.9:
        blur = max(blur, 0.8)  # text read clearly: a low blur score only reflects a plain surface
    b = q.brightness
    bright = 1.0 if 70 <= b <= 235 else _clamp(1 - (70 - b) / 50) if b < 70 else _clamp(1 - (b - 235) / 20)
    glare = _clamp(1 - q.glare_fraction / 0.08)
    text = 0.5 if text_height_px is None else _clamp((text_height_px - 8) / (20 - 8))
    return round(100 * (0.4 * blur + 0.2 * bright + 0.2 * glare + 0.2 * text))


def _rule_subfields(rule: dict[str, Any], packet: Packet) -> list[str]:
    params = rule["check_params"]
    names = list(params.get("subfields", []) or []) + list(params.get("applies_to_subfields", []) or [])
    groups = params.get("subfields_any_of") or []
    if groups:  # the group the packet satisfies best
        names += max(groups, key=lambda g: sum(1 for n in g if packet.get(n)))
    if params.get("fallback_subfields") and not any(packet.get(n) for n in params.get("subfields", [])):
        names += params["fallback_subfields"]
    return list(dict.fromkeys(names))


def _is_automatic(rule: dict[str, Any]) -> bool:
    return rule["check_mode"] != "manual" and rule["validation_type"] not in NON_AUTOMATIC_TYPES


def compute_confidence(ruleset: RuleSet, packet: Packet, facts: FactsResult, engine: EngineOutput,
                       quality: ImageQuality, images: Optional[list[ImageEntry]] = None) -> ConfidenceInfo:
    lines: list[OcrLine] = packet.lines
    by_rule = {r.rule_id: r for r in engine.results}
    tips: list[str] = []

    # --- image quality, per photo with text
    entries = images or []
    per_image: dict[str, int] = {}
    scores = []
    if entries:
        for im in entries:
            label = im.side or im.filename
            img_lines = [ln for ln in lines if ln.image_index == im.index]
            if not img_lines:
                tips.append(f"{label} photo has no readable text: retake it closer, in good light.")
                continue
            h = median(ln.bbox[3] - ln.bbox[1] for ln in img_lines)
            sc = image_quality_score(im.quality, h)
            per_image[label] = sc
            scores.append(sc)
            if im.quality.glare_fraction > 0.03:
                tips.append(f"Glare on the {label} photo: tilt the packet or move away from direct light.")
            if "very blurry" in im.quality.issues or "slightly blurry" in im.quality.issues:
                tips.append(f"The {label} photo is blurry: hold the camera steady and tap to focus.")
            if h < 12:
                tips.append(f"Text on the {label} photo is very small: move closer or use a higher-resolution photo.")
    elif lines:
        h = median(ln.bbox[3] - ln.bbox[1] for ln in lines)
        scores.append(image_quality_score(quality, h))
    iq = round(mean(scores)) if scores else 0

    # --- OCR clarity: length-weighted confidence of evidence lines
    evidence_idx = {i for r in engine.results for e in r.evidence for i in e.line_indices}
    used = [ln for ln in lines if ln.index in evidence_idx] or lines
    total_len = sum(max(1, len(ln.text)) for ln in used)
    ocr = round(100 * sum(ln.confidence * max(1, len(ln.text)) for ln in used) / total_len) if used else 0

    # --- extraction and decisiveness over applicable automatic rules
    applicable = [rule for rule in ruleset.rules
                  if by_rule[rule["id"]].status != "NOT_APPLICABLE" and _is_automatic(rule)]
    field_scores: dict[str, float] = {}
    for rule in applicable:
        for name in _rule_subfields(rule, packet):
            f = packet.fields.get(name)
            if f is not None:
                field_scores[name] = field_confidence(f)
            elif quality.quality == "good":
                field_scores.setdefault(name, 0.0)
    extraction = round(100 * mean(field_scores.values())) if field_scores else None
    decisive = [r for r in (by_rule[rule["id"]] for rule in applicable) if r.status in ("DETECTED", "MISSING")]
    decisiveness = round(100 * len(decisive) / len(applicable)) if applicable else None

    components = {"image_quality": iq if scores else None, "ocr_clarity": ocr if lines else None,
                  "extraction": extraction, "decisiveness": decisiveness}
    present = {k: v for k, v in components.items() if v is not None}
    if present:
        wsum = sum(WEIGHTS[k] for k in present)
        overall = round(sum(WEIGHTS[k] * v for k, v in present.items()) / wsum)
    else:
        overall = 0

    basis, note = "screening", None
    all_na = all(r.status == "NOT_APPLICABLE" for r in engine.results)
    exemption = next((g for g in engine.global_flags if g.level == "info" and (g.id.startswith("R26") or g.id == "R3")), None)
    if all_na and exemption is not None:
        cls = facts.classification or {}
        if facts.sources.get("commodity_category") == "user":
            note = "Exemption decided by the category you set; the score reflects photo and OCR quality only."
        else:
            overall = round(100 * float(cls.get("confidence") or 0))
            note = "Exemption decided by category; confirm category."
            basis = "classification"

    weakest = min(present, key=present.get) if present else None
    if weakest == "ocr_clarity":
        low = sorted((ln for ln in used if ln.confidence < 0.8), key=lambda ln: ln.confidence)[:2]
        if low:
            tips.append("Some text was hard to read (" + ", ".join(f"'{ln.text[:24]}'" for ln in low)
                        + "): retake those areas closer.")
    if weakest == "extraction" or (extraction is not None and extraction < 70):
        unreadable = [n for n, f in packet.fields.items() if f.state == "uncertain"]
        for n in unreadable[:3]:
            tips.append(f"{n.replace('_', ' ').capitalize()} could not be read: photograph the area where it is printed.")
        missing = [n for n, v in field_scores.items() if v == 0.0][:3]
        if missing:
            tips.append("Not found on the photos: " + ", ".join(n.replace("_", " ") for n in missing)
                        + ". Add a photo of the side that shows them.")
    if weakest == "decisiveness":
        unknown = sorted({f for r in engine.results for f in r.unknown_facts})
        if unknown:
            tips.append("Confirm " + ", ".join(u.replace("_", " ") for u in unknown[:3]) + " in Edit packet details.")
        else:
            tips.append("Several rules need a closer look; sharper photos of the declarations help.")
    if basis == "classification" and note and "confirm" in note:
        tips.insert(0, "All rules were exempted by the detected category: confirm the category is right.")

    band = "High" if overall >= 80 else "Medium" if overall >= 60 else "Low"
    return ConfidenceInfo(
        overall=max(0, min(100, overall)), band=band, components=components,
        weakest_factor=LABELS.get(weakest) if weakest else None, tips=list(dict.fromkeys(tips))[:6], basis=basis,
        note=note, per_image=per_image, fields={k: round(v, 3) for k, v in field_scores.items()},
    )


def rule_confidence(result: RuleResult, packet: Packet) -> Optional[float]:
    """Per-rule confidence = calibrated confidence of the fields the rule used (their minimum)."""
    names = [e.subfield for e in result.evidence if e.subfield and e.subfield in packet.fields]
    vals = [field_confidence(packet.fields[n]) for n in names]
    return round(min(vals), 4) if vals else result.confidence
