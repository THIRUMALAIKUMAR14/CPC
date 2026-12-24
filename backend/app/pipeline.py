"""Pipeline orchestration.

run_text_pipeline / evaluate_packet need no OCR model (used by tests and re-evaluation);
analyze_image runs the full image -> OCR -> extraction -> engine flow and builds the report.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

import cv2

from app import storage
from app.config import get_settings
from app.engine.engine import evaluate_rules
from app.engine.facts_builder import build_facts
from app.extraction import llm_extractor
from app.extraction.extractor import apply_overrides, extract
from app.ocr import preprocess, visual
from app.ocr.ocr_engine import get_ocr_engine
from app.ocr.quality_checker import evaluate_image_quality
from app.engine.correction_assistant import generate_correction_guidance
from app.report.confidence import compute_confidence, rule_confidence
from app.rules_loader import RuleSet
from app.schemas import (
    AnalysisReport,
    EngineOutput,
    FactsResult,
    ImageEntry,
    ImageInfo,
    ImageQuality,
    OcrInfo,
    OcrLine,
    Packet,
    VisualSignals,
)

DISCLAIMER = (
    "Preliminary label-declaration screening against the Legal Metrology (Packaged Commodities) Rules, 2011 "
    "(rules reference {version}). This is not a legal determination. Automated OCR can misread text; statuses "
    "other than NOT_APPLICABLE should be confirmed on the physical label."
)

PRE_PRINTING_DISCLAIMER = (
    "Pre-Printing Label Artwork Screening against the Legal Metrology (Packaged Commodities) Rules, 2011 "
    "(rules reference {version}). Preliminary decision-support before final plate-making and print production. "
    "This is not an official legal clearance certificate or guarantee of regulatory approval."
)


@dataclass
class TextPipelineResult:
    packet: Packet
    facts: FactsResult
    engine: EngineOutput


def evaluate_packet(
    ruleset: RuleSet,
    packet: Packet,
    user_facts: Optional[dict[str, Any]] = None,
    quality: Optional[ImageQuality] = None,
    visual_signals: Optional[VisualSignals] = None,
    field_overrides: Optional[dict[str, str]] = None,
    threshold: Optional[float] = None,
    images: Optional[list[ImageEntry]] = None,
) -> TextPipelineResult:
    threshold = get_settings().ocr_conf_threshold if threshold is None else threshold
    if field_overrides:
        packet = apply_overrides(packet, field_overrides)
    facts = build_facts(ruleset, packet, user_facts)
    engine = evaluate_rules(ruleset, packet, facts, quality, visual_signals, threshold)
    for r in engine.results:
        r.confidence = rule_confidence(r, packet)
    engine.summary.confidence = compute_confidence(ruleset, packet, facts, engine, quality or ImageQuality(), images)
    return TextPipelineResult(packet=packet, facts=facts, engine=engine)


def run_text_pipeline(
    ruleset: RuleSet,
    lines: list[OcrLine],
    user_facts: Optional[dict[str, Any]] = None,
    quality: Optional[ImageQuality] = None,
    visual_signals: Optional[VisualSignals] = None,
    field_overrides: Optional[dict[str, str]] = None,
    threshold: Optional[float] = None,
) -> TextPipelineResult:
    threshold = get_settings().ocr_conf_threshold if threshold is None else threshold
    packet = extract(lines, ruleset, image_height=float(quality.height) if quality and quality.height else 0.0,
                     visual=visual_signals, conf_threshold=threshold)
    return evaluate_packet(ruleset, packet, user_facts, quality, visual_signals, field_overrides, threshold)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _report(ruleset: RuleSet, *, analysis_id: str, created_at: str, revision: int, image: ImageInfo,
            quality: ImageQuality, ocr: OcrInfo, visual_signals: VisualSignals, result: TextPipelineResult,
            user_facts: dict[str, Any], field_overrides: dict[str, str], llm_used: bool, warnings: list[str],
            images: Optional[list[ImageEntry]] = None, screening_type: str = "standard",
            draft_metadata: Optional[dict[str, Any]] = None, smart_quality: Optional[dict[str, Any]] = None,
            correction_guidance: Optional[list[dict[str, Any]]] = None, batch_id: Optional[str] = None,
            reviewer_notes: Optional[str] = None) -> AnalysisReport:
    disc = PRE_PRINTING_DISCLAIMER if screening_type == "pre_printing" else DISCLAIMER
    if correction_guidance is None:
        extracted_dict = {k: v.model_dump() for k, v in result.packet.fields.items()}
        correction_guidance = generate_correction_guidance(result.engine.results, extracted_dict)

    return AnalysisReport(
        analysis_id=analysis_id, revision=revision, created_at=created_at, updated_at=_now(),
        rules_version=ruleset.rules_version, schema_version=ruleset.schema_version, image=image,
        image_quality=quality, images=images or [], ocr=ocr, visual=visual_signals, packet=result.packet,
        batch=result.packet.batch, facts=result.facts,
        user_facts=user_facts, field_overrides=field_overrides, results=result.engine.results,
        global_flags=result.engine.global_flags, summary=result.engine.summary, llm_used=llm_used,
        warnings=warnings, disclaimer=disc.format(version=ruleset.rules_version),
        screening_type=screening_type, draft_metadata=draft_metadata, smart_quality=smart_quality,
        correction_guidance=correction_guidance, batch_id=batch_id, reviewer_notes=reviewer_notes,
    )


@dataclass
class ImageInput:
    data: bytes
    filename: str = "upload"
    content_type: str = ""
    side: str = ""




def _combined_quality(entries: list[ImageEntry], all_conf: list[float]) -> ImageQuality:
    """Overall verdict for the engine.

    Single photo: its own quality. Several: photos without recognised text are excluded (they get a retake
    suggestion instead); the packet is 'poor' only if every photo with text is poor, 'fair' if any photo is unclear.
    """
    if len(entries) == 1:
        return entries[0].quality
    label = lambda e: e.side or e.filename  # noqa: E731
    with_text = [e for e in entries if e.line_count > 0]
    unclear = [f"{label(e)} ({', '.join(e.quality.issues) or e.quality.quality})" for e in entries
               if e.quality.quality == "poor" or e.line_count == 0]
    if not with_text or all(e.quality.quality == "poor" for e in with_text):
        level = "poor"
    elif unclear or any(e.quality.quality != "good" for e in with_text):
        level = "fair"
    else:
        level = "good"
    issues = [f"{label(e)}: {issue}" for e in entries for issue in e.quality.issues]
    return entries[0].quality.model_copy(update={
        "quality": level, "issues": issues, "photos_total": len(entries), "unclear_photos": unclear,
        "mean_ocr_confidence": round(sum(all_conf) / len(all_conf), 3) if all_conf else None,
    })


def _field_measurements(images: list, lines: list[OcrLine], signals: VisualSignals, packet: Packet) -> VisualSignals:
    """Contrast / text height of MRP and net quantity, measured on the photo the text came from."""
    out = signals.model_copy(deep=True)
    by_index = {ln.index: ln for ln in lines}
    for name in ("mrp", "net_quantity"):
        f = packet.get(name)
        used = [by_index[i] for i in (f.line_indices if f else []) if i in by_index]
        if not used:
            continue
        img_i = used[0].image_index
        same = [ln for ln in used if ln.image_index == img_i]
        bbox = [min(ln.bbox[0] for ln in same), min(ln.bbox[1] for ln in same),
                max(ln.bbox[2] for ln in same), max(ln.bbox[3] for ln in same)]
        ratio = visual.contrast_ratio(images[img_i], bbox)
        if ratio is not None:
            out.contrast[name] = ratio
        out.text_height_px[name] = round(bbox[3] - bbox[1], 1)
    return out


def packet_from_lines(ruleset: RuleSet, lines: list[OcrLine], images: list[ImageEntry],
                      signals: Optional[VisualSignals] = None, threshold: Optional[float] = None) -> Packet:
    """Lines in each photo's own coordinates -> layout (rotation, columns, blocks, photos stacked) -> packet."""
    threshold = get_settings().ocr_conf_threshold if threshold is None else threshold
    primary_height = float(images[0].height) if images else 0.0
    return extract(lines, ruleset, image_height=primary_height, visual=signals, conf_threshold=threshold, images=images)


def run_multi_image_text_pipeline(ruleset: RuleSet, lines: list[OcrLine], images: list[ImageEntry],
                                  user_facts: Optional[dict[str, Any]] = None,
                                  field_overrides: Optional[dict[str, str]] = None,
                                  threshold: Optional[float] = None) -> TextPipelineResult:
    """Real multi-photo OCR output (e.g. a regression fixture) -> facts -> rules, without the OCR model."""
    packet = packet_from_lines(ruleset, lines, images, threshold=threshold)
    quality = _combined_quality(images, [ln.confidence for ln in lines])
    return evaluate_packet(ruleset, packet, user_facts, quality, None, field_overrides, threshold, images)


def analyze_images(
    ruleset: RuleSet,
    inputs: list[ImageInput],
    user_facts: Optional[dict[str, Any]] = None,
    persist: bool = True,
    screening_type: str = "standard",
    draft_metadata: Optional[dict[str, Any]] = None,
    batch_id: Optional[str] = None,
    reviewer_notes: Optional[str] = None,
    smart_quality: Optional[dict[str, Any]] = None,
) -> AnalysisReport:
    """Analyse one packet from 1..n photos (front, back, sides). inputs[0] is the primary photo."""
    if not inputs:
        raise preprocess.ImageDecodeError("no image uploaded")
    settings = get_settings()
    user_facts = dict(user_facts or {})
    # validate user facts before spending time on OCR
    build_facts(ruleset, Packet(), user_facts)

    if smart_quality is None and inputs:
        smart_quality = evaluate_image_quality(inputs[0].data, inputs[0].filename)

    decoded = []
    for inp in inputs:
        try:
            decoded.append(preprocess.decode_image(inp.data))
        except preprocess.ImageDecodeError as exc:
            raise preprocess.ImageDecodeError(f"{inp.filename}: {exc}" if len(inputs) > 1 else str(exc)) from exc

    engine = get_ocr_engine()
    all_lines: list[OcrLine] = []     # per-image coordinates (reported, drawn on each photo)
    entries: list[ImageEntry] = []
    total_ms = 0
    for i, (inp, img) in enumerate(zip(inputs, decoded)):
        quality = preprocess.assess_quality(img)
        read = engine.read(img, quality)
        lines, ms = read.lines, read.duration_ms
        total_ms += ms
        quality = preprocess.apply_ocr_confidence(quality, [ln.confidence for ln in lines])
        for ln in lines:
            all_lines.append(ln.model_copy(update={"index": len(all_lines), "image_index": i}))
        entries.append(ImageEntry(index=i, filename=inp.filename, content_type=inp.content_type, side=inp.side,
                                  width=img.shape[1], height=img.shape[0],
                                  ocr_input_width=read.ocr_input_width, ocr_input_height=read.ocr_input_height,
                                  quality=quality, ocr_duration_ms=ms, line_count=len(lines), text_rotation=read.rotation,
                                  ocr_passes=read.passes))

    warnings: list[str] = []
    signals = visual.image_signals(decoded[0])
    for b in signals.barcodes:
        b["image_index"] = 0
    for i, img in enumerate(decoded[1:], start=1):
        extra, _ = visual.detect_barcodes(img)
        signals.barcodes += [{**b, "image_index": i} for b in extra]
    if signals.barcode_backend == "none":
        warnings.append("Barcode detection unavailable on this system.")

    packet = packet_from_lines(ruleset, all_lines, entries, signals, settings.ocr_conf_threshold)
    packet, filled, llm_warnings = llm_extractor.fill_missing(packet)
    warnings += llm_warnings
    signals = _field_measurements(decoded, all_lines, signals, packet)

    quality = _combined_quality(entries, [ln.confidence for ln in all_lines])
    result = evaluate_packet(ruleset, packet, user_facts, quality, signals, images=entries)
    analysis_id = storage.new_analysis_id()
    primary = entries[0]
    report = _report(
        ruleset, analysis_id=analysis_id, created_at=_now(), revision=1,
        image=ImageInfo(filename=primary.filename, content_type=primary.content_type,
                        width=primary.width, height=primary.height,
                        ocr_input_width=primary.ocr_input_width, ocr_input_height=primary.ocr_input_height),
        quality=quality, ocr=OcrInfo(engine=engine.name, duration_ms=total_ms, lines=all_lines),
        visual_signals=signals, result=result, user_facts=user_facts, field_overrides={},
        llm_used=bool(filled), warnings=warnings, images=entries,
        screening_type=screening_type, draft_metadata=draft_metadata, batch_id=batch_id,
        reviewer_notes=reviewer_notes, smart_quality=smart_quality,
    )
    if persist:
        for i, (inp, img) in enumerate(zip(inputs, decoded)):
            if inp.data.startswith(b"\xff\xd8\xff"):
                data = inp.data
            else:
                ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
                data = jpg.tobytes() if ok else inp.data
            if i == 0:
                storage.save_image(analysis_id, data, ".jpg")
            else:
                storage.save_extra_image(analysis_id, i, data)
        storage.save_base_packet(analysis_id, packet)
        storage.save_report(report)
    return report


def analyze_image(
    ruleset: RuleSet,
    data: bytes,
    filename: str = "upload",
    content_type: str = "",
    user_facts: Optional[dict[str, Any]] = None,
    persist: bool = True,
) -> AnalysisReport:
    """Single-photo analysis (kept for the original API and scripts)."""
    return analyze_images(ruleset, [ImageInput(data, filename, content_type)], user_facts, persist)


def reevaluate(ruleset: RuleSet, analysis_id: str, user_facts: dict[str, Any],
               field_overrides: dict[str, str]) -> AnalysisReport:
    """Re-run facts + engine with new user facts / field corrections (no OCR)."""
    previous = storage.load_report(analysis_id)
    base_packet = storage.load_base_packet(analysis_id)
    result = evaluate_packet(ruleset, base_packet, user_facts, previous.image_quality, previous.visual,
                             field_overrides, images=previous.images or None)
    report = _report(
        ruleset, analysis_id=analysis_id, created_at=previous.created_at, revision=previous.revision + 1,
        image=previous.image, quality=previous.image_quality, ocr=previous.ocr, visual_signals=previous.visual,
        result=result, user_facts=user_facts, field_overrides=field_overrides, llm_used=previous.llm_used,
        warnings=previous.warnings, images=previous.images,
    )
    storage.save_report(report)
    return report
