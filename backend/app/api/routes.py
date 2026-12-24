"""HTTP API (mounted under /api)."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

import asyncio
import uuid
from datetime import datetime, timezone
from app import storage

from app.config import get_settings
from app.engine.facts_builder import ASSUMED_FALSE, FactValidationError
from app.ocr.ocr_engine import get_ocr_engine
from app.ocr.preprocess import ImageDecodeError
from app.ocr.visual import barcode_backend
from app.ocr.quality_checker import evaluate_image_quality
from app.ocr.pdf_utils import extract_images_from_pdf
from app.pipeline import ImageInput, analyze_images, reevaluate
from app.report.pdf_report import PdfUnavailable, build_pdf, pdf_available
from app.rules_loader import RulesValidationError, get_ruleset, reload_ruleset
from app.schemas import (
    AnalysisReport,
    BulkItemResult,
    BulkScreeningResponse,
    HealthResponse,
    ReevaluateRequest,
    RulesReloadResponse,
    SmartQualityResponse,
)

from app.auth.dependencies import get_current_user, get_optional_current_user
from app.api.auth_routes import router as auth_router
from app.api.admin_routes import router as admin_router
from app.api.scan_routes import router as scan_router, save_scan_to_mongodb, verify_scan_access
from app.db import get_batches_col, get_scans_col

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

# Subrouters
router.include_router(auth_router)
router.include_router(admin_router)
router.include_router(scan_router)

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp", "image/bmp", "image/tiff", "application/pdf"}



def _parse_facts(facts: Optional[str]) -> dict[str, Any]:
    if not facts:
        return {}
    try:
        value = json.loads(facts)
    except json.JSONDecodeError as exc:
        raise HTTPException(422, detail={"message": "facts must be a JSON object", "errors": [str(exc)]}) from exc
    if not isinstance(value, dict):
        raise HTTPException(422, detail={"message": "facts must be a JSON object", "errors": []})
    return value


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    rs = get_ruleset()
    engine = get_ocr_engine()
    s = get_settings()
    return HealthResponse(
        status="ok", ocr_ready=engine.ready, ocr_error=engine.error, rules_version=rs.rules_version,
        rules_count=len(rs.rules), llm_enabled=s.llm_active, barcode_backend=barcode_backend(),
        pdf_available=pdf_available(),
    )


MAX_IMAGES = 6


def _parse_sides(sides: Optional[str], n: int) -> list[str]:
    if not sides:
        return [""] * n
    try:
        value = json.loads(sides)
    except json.JSONDecodeError as exc:
        raise HTTPException(422, detail={"message": "sides must be a JSON list of strings", "errors": [str(exc)]}) from exc
    if not isinstance(value, list):
        raise HTTPException(422, detail={"message": "sides must be a JSON list of strings", "errors": []})
    return [str(v)[:20] if v is not None else "" for v in value[:n]] + [""] * max(0, n - len(value))


@router.post("/quality-check", response_model=SmartQualityResponse)
async def check_image_quality(file: UploadFile = File(...)) -> SmartQualityResponse:
    """Validate uploaded image quality (blur, lighting, glare, resolution, cropping, corrupt) before OCR."""
    settings = get_settings()
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read()
    if len(data) > limit:
        raise HTTPException(413, detail=f"File exceeds maximum upload size of {settings.max_upload_mb} MB")

    filename = file.filename or "upload"
    is_pdf = (file.content_type == "application/pdf") or filename.lower().endswith(".pdf")
    if is_pdf:
        # Extract first page image for quality check
        images = extract_images_from_pdf(data)
        if not images:
            raise HTTPException(400, detail="Could not extract renderable images from uploaded PDF artwork.")
        data = images[0]

    report = evaluate_image_quality(data, filename=filename)
    return SmartQualityResponse(**report)


@router.post("/analyze", response_model=AnalysisReport)
async def analyze(
    file: Optional[UploadFile] = File(None),
    files: Optional[list[UploadFile]] = File(None),
    facts: Optional[str] = Form(None),
    sides: Optional[str] = Form(None),
    screening_type: Optional[str] = Form("standard"),
    draft_name: Optional[str] = Form(None),
    label_version: Optional[str] = Form(None),
    product_name: Optional[str] = Form(None),
    notes: Optional[str] = Form(None),
    batch_id: Optional[str] = Form(None),
    current_user: Optional[dict] = Depends(get_optional_current_user),
) -> AnalysisReport:
    """One packet: `file` (single photo) and/or `files` (up to 6 photos; the first is the primary). Supports images and PDF artwork proofs."""
    settings = get_settings()
    uploads = ([file] if file is not None else []) + list(files or [])
    if not uploads:
        raise HTTPException(422, detail={"message": "upload at least one image as 'file' or 'files'", "errors": []})
    if len(uploads) > MAX_IMAGES:
        raise HTTPException(422, detail={"message": f"at most {MAX_IMAGES} images per packet", "errors": []})
    limit = settings.max_upload_mb * 1024 * 1024
    side_names = _parse_sides(sides, len(uploads))
    inputs: list[ImageInput] = []
    for up, side in zip(uploads, side_names):
        fname = Path(up.filename or "upload").name
        content_type = up.content_type or ""
        is_pdf = content_type == "application/pdf" or fname.lower().endswith(".pdf")
        if content_type and (content_type not in ALLOWED_TYPES) and not is_pdf:
            raise HTTPException(415, detail=f"Unsupported file type {content_type}; upload JPEG, PNG, WebP, BMP, TIFF, or PDF.")
        data = up.file.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, detail=f"Image larger than {settings.max_upload_mb} MB.")

        if is_pdf:
            extracted_pages = extract_images_from_pdf(data)
            if not extracted_pages:
                raise HTTPException(400, detail=f"No extractable raster images found in PDF file '{fname}'.")
            for page_idx, page_bytes in enumerate(extracted_pages):
                inputs.append(ImageInput(page_bytes, f"{fname}_page_{page_idx+1}.png", "image/png", side or f"Page {page_idx+1}"))
        else:
            inputs.append(ImageInput(data, fname, content_type, side))

    user_facts = _parse_facts(facts)

    draft_meta = None
    stype = (screening_type or "standard").strip().lower()
    if stype == "pre_printing" or draft_name or label_version:
        draft_meta = {
            "draft_name": draft_name or "Draft Artwork",
            "label_version": label_version or "v1.0",
            "product_name": product_name or "",
            "is_draft": True,
        }
        if stype != "pre_printing":
            stype = "pre_printing"

    try:
        get_ocr_engine().load()
    except Exception as exc:
        raise HTTPException(503, detail=f"OCR engine unavailable: {get_ocr_engine().error or exc}") from exc
    try:
        report = analyze_images(
            get_ruleset(),
            inputs,
            user_facts=user_facts,
            screening_type=stype,
            draft_metadata=draft_meta,
            batch_id=batch_id,
            reviewer_notes=notes,
        )
        # If user is logged in, link and save scan history in MongoDB
        if current_user:
            try:
                await save_scan_to_mongodb(report, current_user)
            except Exception as e:
                log.error("Failed to store scan %s in MongoDB: %s", report.analysis_id, e, exc_info=True)
                report.warnings.append(f"Scan history persistence failed: {e}")
        return report
    except ImageDecodeError as exc:
        raise HTTPException(400, detail=str(exc)) from exc
    except FactValidationError as exc:
        raise HTTPException(422, detail={"message": "invalid facts", "errors": exc.errors}) from exc



@router.post("/reevaluate", response_model=AnalysisReport)
async def reevaluate_endpoint(
    req: ReevaluateRequest,
    current_user: Optional[dict] = Depends(get_optional_current_user),
) -> AnalysisReport:
    try:
        scans_col = get_scans_col()
        existing_scan = await scans_col.find_one({"$or": [{"scan_id": req.analysis_id}, {"scanId": req.analysis_id}]})
        if existing_scan and (existing_scan.get("user_id") or existing_scan.get("userId")):
            verify_scan_access(existing_scan, current_user)

        report = reevaluate(get_ruleset(), req.analysis_id, req.facts, req.field_overrides)
        if current_user:
            try:
                await save_scan_to_mongodb(report, current_user)
            except Exception as e:
                log.error("Failed to update scan %s in MongoDB: %s", req.analysis_id, e, exc_info=True)
                report.warnings.append(f"Scan history persistence update failed: {e}")
        return report
    except storage.NotFound as exc:
        raise HTTPException(404, detail=f"analysis {req.analysis_id} not found") from exc
    except FactValidationError as exc:
        raise HTTPException(422, detail={"message": "invalid facts", "errors": exc.errors}) from exc


@router.get("/analysis/{analysis_id}", response_model=AnalysisReport)
async def get_analysis(
    analysis_id: str,
    current_user: Optional[dict] = Depends(get_optional_current_user),
) -> AnalysisReport:
    try:
        scans_col = get_scans_col()
        scan = await scans_col.find_one({"$or": [{"scan_id": analysis_id}, {"scanId": analysis_id}]})
        if scan and (scan.get("user_id") or scan.get("userId")):
            verify_scan_access(scan, current_user)
        return storage.load_report(analysis_id)
    except storage.NotFound as exc:
        raise HTTPException(404, detail="analysis not found") from exc


@router.get("/analysis/{analysis_id}/image")
async def get_image(
    analysis_id: str,
    index: int = 0,
    current_user: Optional[dict] = Depends(get_optional_current_user),
) -> FileResponse:
    try:
        scans_col = get_scans_col()
        scan = await scans_col.find_one({"$or": [{"scan_id": analysis_id}, {"scanId": analysis_id}]})
        if scan and (scan.get("user_id") or scan.get("userId")):
            verify_scan_access(scan, current_user)
        return FileResponse(storage.image_path(analysis_id, index))
    except storage.NotFound as exc:
        raise HTTPException(404, detail="image not found") from exc


@router.get("/report/{analysis_id}/pdf")
async def get_pdf(
    analysis_id: str,
    current_user: Optional[dict] = Depends(get_optional_current_user),
) -> Response:
    try:
        scans_col = get_scans_col()
        scan = await scans_col.find_one({"$or": [{"scan_id": analysis_id}, {"scanId": analysis_id}]})
        if scan and (scan.get("user_id") or scan.get("userId")):
            verify_scan_access(scan, current_user)
        report = storage.load_report(analysis_id)
    except storage.NotFound as exc:
        raise HTTPException(404, detail="analysis not found") from exc
    try:
        pdf = build_pdf(report, user=current_user)
    except PdfUnavailable as exc:
        raise HTTPException(503, detail=str(exc)) from exc
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="label-report-{analysis_id}.pdf"'})


@router.post("/bulk-analyze", response_model=BulkScreeningResponse)
async def bulk_analyze(
    files: list[UploadFile] = File(...),
    facts: Optional[str] = Form(None),
    batch_name: Optional[str] = Form(None),
    current_user: Optional[dict] = Depends(get_optional_current_user),
) -> BulkScreeningResponse:
    """Screen multiple product labels in a single batch with bounded concurrency and isolated results."""
    settings = get_settings()
    if not files:
        raise HTTPException(422, detail="No files uploaded for bulk screening.")
    if len(files) > settings.bulk_max_files:
        raise HTTPException(422, detail=f"Maximum allowed files per bulk screening batch is {settings.bulk_max_files}. Received {len(files)}.")

    try:
        get_ocr_engine().load()
    except Exception as exc:
        raise HTTPException(503, detail=f"OCR engine unavailable: {get_ocr_engine().error or exc}") from exc

    limit = settings.max_upload_mb * 1024 * 1024
    user_facts = _parse_facts(facts)
    batch_id = f"batch_{uuid.uuid4().hex[:10]}"
    semaphore = asyncio.Semaphore(settings.bulk_max_concurrent_workers)

    async def _process_item(idx: int, up: UploadFile) -> BulkItemResult:
        async with semaphore:
            fname = Path(up.filename or f"item_{idx + 1}").name
            try:
                data = await up.read()
                if len(data) > limit:
                    return BulkItemResult(index=idx, filename=fname, status="failed", error=f"Exceeds {settings.max_upload_mb} MB limit")

                content_type = up.content_type or ""
                is_pdf = content_type == "application/pdf" or fname.lower().endswith(".pdf")
                if content_type and (content_type not in ALLOWED_TYPES) and not is_pdf:
                    return BulkItemResult(index=idx, filename=fname, status="failed", error=f"Unsupported format {content_type}")

                q_data = data
                if is_pdf:
                    pdf_imgs = extract_images_from_pdf(data)
                    if not pdf_imgs:
                        return BulkItemResult(index=idx, filename=fname, status="failed", error="No renderable image inside PDF artwork")
                    q_data = pdf_imgs[0]
                    inputs = [ImageInput(img, f"{fname}_p{p+1}.png", "image/png", f"Page {p+1}") for p, img in enumerate(pdf_imgs)]
                else:
                    inputs = [ImageInput(data, fname, content_type, "Front")]

                q_report = evaluate_image_quality(q_data, filename=fname)
                q_status = q_report.get("overall_status", "fair")

                report = analyze_images(
                    get_ruleset(),
                    inputs,
                    user_facts=user_facts,
                    screening_type="bulk",
                    batch_id=batch_id,
                )

                if current_user:
                    try:
                        await save_scan_to_mongodb(report, current_user)
                    except Exception as e:
                        log.error("Failed to store scan for item %s in MongoDB: %s", fname, e)

                pname = fname
                if report.packet and report.packet.fields and "product_name" in report.packet.fields:
                    val = report.packet.fields["product_name"].value
                    if val:
                        pname = str(val)
                cat = "general"
                if report.facts and report.facts.facts:
                    cat = str(report.facts.facts.get("commodity_category", "general"))

                return BulkItemResult(
                    index=idx,
                    filename=fname,
                    status="completed",
                    scan_id=report.analysis_id,
                    product_name=pname,
                    category=cat,
                    compliance_score=report.summary.compliance_score if report.summary else None,
                    status_counts={k: int(v) for k, v in report.summary.counts.items()} if report.summary else {},
                    quality_status=q_status,
                )
            except Exception as e:
                log.error("Bulk item %s failed: %s", fname, e, exc_info=True)
                return BulkItemResult(index=idx, filename=fname, status="failed", error=str(e))

    items = await asyncio.gather(*(_process_item(i, f) for i, f in enumerate(files)))
    completed_cnt = sum(1 for it in items if it.status == "completed")
    failed_cnt = sum(1 for it in items if it.status == "failed")
    from datetime import datetime, timezone
    now_dt = datetime.now(timezone.utc)
    now_str = now_dt.isoformat()

    batch_doc = {
        "batch_id": batch_id,
        "batchId": batch_id,
        "batch_name": batch_name or f"Batch_{now_dt.strftime('%Y%m%d_%H%M%S')}",
        "user_id": str(current_user["_id"]) if current_user else None,
        "user_email": current_user.get("email") if current_user else None,
        "created_at": now_dt,
        "createdAt": now_str,
        "total_files": len(files),
        "completed_count": completed_cnt,
        "failed_count": failed_cnt,
        "status": "completed" if failed_cnt == 0 else ("failed" if completed_cnt == 0 else "partially_completed"),
        "items": [it.model_dump() for it in items],
    }

    try:
        batches_col = get_batches_col()
        await batches_col.insert_one(batch_doc)
    except Exception as e:
        log.error("Failed to store batch %s in MongoDB: %s", batch_id, e)

    return BulkScreeningResponse(
        batch_id=batch_id,
        created_at=now_str,
        total_files=len(files),
        completed_count=completed_cnt,
        failed_count=failed_cnt,
        items=items,
    )


@router.get("/batches")
async def list_batches(
    current_user: Optional[dict] = Depends(get_optional_current_user),
) -> list[dict]:
    """Retrieve user batches or all batches for inspectors/admins."""
    batches_col = get_batches_col()
    query: dict[str, Any] = {}
    if current_user and current_user.get("role") not in ("admin", "officer"):
        query["$or"] = [{"user_id": str(current_user["_id"])}, {"user_email": current_user.get("email")}]

    cursor = batches_col.find(query).sort("created_at", -1).limit(50)
    results = []
    async for b in cursor:
        b["_id"] = str(b["_id"])
        if isinstance(b.get("created_at"), datetime):
            b["created_at"] = b["created_at"].isoformat()
        results.append(b)
    return results


@router.get("/batches/{batch_id}")
async def get_batch_by_id(
    batch_id: str,
    current_user: Optional[dict] = Depends(get_optional_current_user),
) -> dict:
    """Retrieve details of a specific bulk screening batch."""
    batches_col = get_batches_col()
    batch = await batches_col.find_one({"$or": [{"batch_id": batch_id}, {"batchId": batch_id}]})
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found.")

    if current_user and current_user.get("role") not in ("admin", "officer"):
        b_uid = batch.get("user_id") or batch.get("userId")
        if b_uid and b_uid != str(current_user["_id"]) and batch.get("user_email") != current_user.get("email"):
            raise HTTPException(status_code=403, detail="Not authorized to access this batch.")

    batch["_id"] = str(batch["_id"])
    if isinstance(batch.get("created_at"), datetime):
        batch["created_at"] = batch["created_at"].isoformat()
    return batch



@router.get("/rules")
def get_rules() -> dict[str, Any]:
    rs = get_ruleset()
    raw = rs.raw
    return {
        "metadata": raw["metadata"],
        "sha256": rs.sha256,
        "status_definitions": raw["status_definitions"],
        "condition_dsl": raw["condition_dsl"],
        "fact_definitions": raw["fact_definitions"],
        "assumed_false_facts": [f for f in ASSUMED_FALSE if f in raw["fact_definitions"]],
        "chapter_applicability": raw["chapter_applicability"],
        "exemptions": raw["exemptions"],
        "rules": rs.rules,
        "omitted_provisions": raw["omitted_provisions"],
        "out_of_scope_for_label_screening": raw["out_of_scope_for_label_screening"],
    }


@router.post("/rules/reload", response_model=RulesReloadResponse)
def rules_reload() -> RulesReloadResponse:
    try:
        rs = reload_ruleset()
    except RulesValidationError as exc:
        raise HTTPException(422, detail={"message": "rules.json is invalid; previous rules kept", "errors": exc.errors}) from exc
    return RulesReloadResponse(reloaded=True, rules_version=rs.rules_version, rules_count=len(rs.rules), sha256=rs.sha256)
