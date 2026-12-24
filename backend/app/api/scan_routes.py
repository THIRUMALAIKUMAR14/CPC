"""Scan history and scan management API endpoints backed by MongoDB."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from app import storage
from app.auth.dependencies import get_current_user, get_optional_current_user
from app.auth.schemas import UserRole
from app.db import get_scans_col
from app.schemas import AnalysisReport

log = logging.getLogger(__name__)
router = APIRouter(prefix="/scans", tags=["Scans"])


async def save_scan_to_mongodb(report: AnalysisReport, user: dict) -> dict:
    """Store structured scan record in MongoDB linked to user."""
    scans_col = get_scans_col()

    # 1. Product Name & Generic Name
    product_name = "Unnamed Product"
    generic_name = ""
    try:
        if report.packet and report.packet.fields:
            if "product_name" in report.packet.fields and report.packet.fields["product_name"].value:
                val = str(report.packet.fields["product_name"].value).strip()
                if val:
                    product_name = val
            if "generic_name" in report.packet.fields and report.packet.fields["generic_name"].value:
                val = str(report.packet.fields["generic_name"].value).strip()
                if val:
                    generic_name = val
    except Exception as e:
        log.debug("Error extracting product/generic name: %s", e)

    # 2. Category
    category = "general"
    try:
        if report.facts and report.facts.facts:
            cat = str(report.facts.facts.get("commodity_category", "general")).strip()
            if cat:
                category = cat
    except Exception as e:
        log.debug("Error extracting commodity category: %s", e)

    # 3. Counts & Score
    counts = report.summary.counts if report.summary and report.summary.counts else {}
    score = report.summary.compliance_score if report.summary else None

    detected_count = int(counts.get("DETECTED", 0))
    missing_count = int(counts.get("MISSING", 0))
    review_required_count = int(counts.get("REVIEW_REQUIRED", 0))
    ocr_uncertain_count = int(counts.get("OCR_UNCERTAIN", 0))
    not_applicable_count = int(counts.get("NOT_APPLICABLE", 0))

    # 4. Summary of rule results (use report.results)
    rule_summaries = []
    results_list = getattr(report, "results", None) or []
    for r in results_list:
        rule_summaries.append({
            "rule_id": r.rule_id,
            "rule_no": r.rule_no,
            "sub_rule": r.sub_rule,
            "chapter": r.chapter,
            "title": r.title,
            "field": r.field,
            "severity": r.severity,
            "status": r.status.value if hasattr(r.status, "value") else str(r.status),
            "reason": r.reason,
            "evidence": [e.model_dump() for e in r.evidence] if r.evidence else [],
        })

    # 5. Summary of extracted fields
    extracted_summary = {}
    if report.packet and report.packet.fields:
        for fname, fval in report.packet.fields.items():
            field_state = getattr(fval, "state", "found")
            extracted_summary[fname] = {
                "value": fval.value,
                "raw_text": getattr(fval, "raw_text", ""),
                "confidence": getattr(fval, "confidence", 0.0),
                "state": field_state,
                "status": field_state,
            }

    # 6. Image metadata
    image_meta = []
    if report.images:
        for im in report.images:
            image_meta.append({
                "index": im.index,
                "side": im.side,
                "filename": im.filename,
                "width": im.width,
                "height": im.height,
            })

    now_utc = datetime.now(timezone.utc)
    created_at_dt = now_utc
    if getattr(report, "created_at", None):
        try:
            created_at_dt = datetime.fromisoformat(report.created_at.replace("Z", "+00:00"))
        except Exception:
            created_at_dt = now_utc

    user_id_str = str(user["_id"])
    org_id = str(user.get("organization_name") or user.get("organization_id") or "")

    scan_doc = {
        # Identifiers
        "scan_id": report.analysis_id,
        "scanId": report.analysis_id,
        "user_id": user_id_str,
        "userId": user_id_str,
        "organization_id": org_id,
        "organizationId": org_id,

        # User metadata
        "user_name": user.get("name", "Unknown"),
        "user_email": user.get("email", ""),
        "user_role": user.get("role", ""),

        # Product & Category
        "product_name": product_name,
        "productName": product_name,
        "common_name": generic_name,
        "generic_name": generic_name,
        "genericName": generic_name,
        "category": category,

        # Metrics & Score
        "compliance_score": score,
        "complianceScore": score,
        "detected_count": detected_count,
        "detectedCount": detected_count,
        "missing_count": missing_count,
        "missingCount": missing_count,
        "review_required_count": review_required_count,
        "reviewRequiredCount": review_required_count,
        "ocr_uncertain_count": ocr_uncertain_count,
        "ocrUncertainCount": ocr_uncertain_count,
        "not_applicable_count": not_applicable_count,
        "notApplicableCount": not_applicable_count,
        "status_counts": {k: int(v) for k, v in counts.items()} if isinstance(counts, dict) else {},

        # Image & Fields
        "image_count": len(report.images) if report.images else 1,
        "imageCount": len(report.images) if report.images else 1,
        "image_metadata": image_meta,
        "extracted_fields": extracted_summary,
        "extractedFields": extracted_summary,
        "rule_results": rule_summaries,
        "ruleResults": rule_summaries,

        # Report reference & Status
        "report_reference": f"/api/analysis/{report.analysis_id}",
        "reportReference": f"/api/analysis/{report.analysis_id}",
        "status": "completed",
        "screening_type": getattr(report, "screening_type", "standard"),
        "draft_metadata": getattr(report, "draft_metadata", None),
        "smart_quality": getattr(report, "smart_quality", None),
        "correction_guidance": getattr(report, "correction_guidance", None),
        "batch_id": getattr(report, "batch_id", None),
        "reviewer_notes": getattr(report, "reviewer_notes", None),
        "report_metadata": {
            "rules_version": getattr(report, "rules_version", "2026.09.30-1"),
            "schema_version": getattr(report, "schema_version", "1.0.0"),
            "revision": getattr(report, "revision", 1),
            "llm_used": bool(getattr(report, "llm_used", False)),
        },

        # Timestamps
        "created_at": created_at_dt,
        "createdAt": created_at_dt,
        "screened_at": created_at_dt,
        "screenedAt": created_at_dt,
        "updated_at": now_utc,
    }

    result = await scans_col.update_one(
        {"scan_id": report.analysis_id},
        {"$set": scan_doc},
        upsert=True,
    )
    if not (result.acknowledged and (result.upserted_id is not None or result.matched_count > 0 or result.modified_count > 0)):
        raise RuntimeError("MongoDB update_one failed to acknowledge scan persistence")

    log.info("Persisted scan %s in MongoDB for user %s (ID: %s)", report.analysis_id, user.get("email"), user_id_str)
    return scan_doc


def verify_scan_access(scan_doc: dict, current_user: Optional[dict]) -> None:
    """Check that user owns this scan or has Admin / Officer privileges."""
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required to view this scan.",
        )
    user_role = current_user.get("role")
    if user_role in (UserRole.ADMIN.value, UserRole.OFFICER.value):
        return
    scan_owner_id = str(scan_doc.get("user_id") or scan_doc.get("userId") or "")
    if scan_owner_id and scan_owner_id != str(current_user.get("_id")):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access forbidden: You do not have permission to view this scan.",
        )


@router.get("")
async def list_scans(
    current_user: dict = Depends(get_current_user),
    category: Optional[str] = Query(None),
    screening_type: Optional[str] = Query(None),
    batch_id: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    skip: int = Query(0, ge=0),
) -> dict:
    """Retrieve scan history.
    
    Scoped strictly to the user's ID for Manufacturer and Retailer roles.
    Admins and Officers can access all system scans.
    """
    scans_col = get_scans_col()
    and_conditions: list[dict[str, Any]] = []

    user_role = current_user.get("role")
    if user_role not in (UserRole.ADMIN.value, UserRole.OFFICER.value):
        user_id_str = str(current_user["_id"])
        and_conditions.append({
            "$or": [
                {"user_id": user_id_str},
                {"userId": user_id_str},
            ]
        })

    if category:
        and_conditions.append({"category": category})
    if screening_type:
        and_conditions.append({"screening_type": screening_type})
    if batch_id:
        and_conditions.append({"batch_id": batch_id})

    if search and search.strip():
        term = re.escape(search.strip())
        regex = {"$regex": term, "$options": "i"}
        and_conditions.append({
            "$or": [
                {"product_name": regex},
                {"productName": regex},
                {"common_name": regex},
                {"generic_name": regex},
                {"genericName": regex},
                {"scan_id": regex},
                {"scanId": regex},
                {"user_name": regex},
                {"draft_metadata.draft_name": regex},
            ]
        })

    query = {"$and": and_conditions} if and_conditions else {}

    total = await scans_col.count_documents(query)
    cursor = scans_col.find(query).sort("created_at", -1).skip(skip).limit(limit)
    scans = await cursor.to_list(length=limit)

    cleaned = []
    for s in scans:
        s["_id"] = str(s["_id"])
        for dt_key in ("created_at", "createdAt", "screened_at", "screenedAt", "updated_at"):
            if isinstance(s.get(dt_key), datetime):
                s[dt_key] = s[dt_key].isoformat()
        cleaned.append(s)

    return {"total": total, "scans": cleaned, "limit": limit, "skip": skip}


@router.get("/compare/{scan_id_1}/{scan_id_2}")
async def compare_scans(
    scan_id_1: str,
    scan_id_2: str,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Compare two scans or label artwork drafts to see what findings changed."""
    scans_col = get_scans_col()
    scan1 = await scans_col.find_one({"$or": [{"scan_id": scan_id_1}, {"scanId": scan_id_1}]})
    scan2 = await scans_col.find_one({"$or": [{"scan_id": scan_id_2}, {"scanId": scan_id_2}]})
    if not scan1 or not scan2:
        raise HTTPException(status_code=404, detail="One or both scans not found.")
    verify_scan_access(scan1, current_user)
    verify_scan_access(scan2, current_user)

    rules1 = {r["rule_id"]: r for r in scan1.get("rule_results", [])}
    rules2 = {r["rule_id"]: r for r in scan2.get("rule_results", [])}

    all_rule_ids = sorted(list(set(rules1.keys()) | set(rules2.keys())))
    differences = []
    for rid in all_rule_ids:
        r1 = rules1.get(rid)
        r2 = rules2.get(rid)
        s1 = r1["status"] if r1 else "NOT_EVALUATED"
        s2 = r2["status"] if r2 else "NOT_EVALUATED"
        changed = s1 != s2
        differences.append({
            "rule_id": rid,
            "title": (r2 or r1 or {}).get("title", ""),
            "status_before": s1,
            "status_after": s2,
            "changed": changed,
        })

    return {
        "scan_1": {
            "scan_id": scan1["scan_id"],
            "product_name": scan1.get("product_name"),
            "compliance_score": scan1.get("compliance_score"),
            "draft_metadata": scan1.get("draft_metadata"),
            "created_at": str(scan1.get("created_at")),
        },
        "scan_2": {
            "scan_id": scan2["scan_id"],
            "product_name": scan2.get("product_name"),
            "compliance_score": scan2.get("compliance_score"),
            "draft_metadata": scan2.get("draft_metadata"),
            "created_at": str(scan2.get("created_at")),
        },
        "score_delta": round((scan2.get("compliance_score") or 0) - (scan1.get("compliance_score") or 0), 1),
        "differences": differences,
    }


@router.patch("/{scan_id}/notes")
async def update_scan_notes(
    scan_id: str,
    payload: dict,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Update reviewer notes or mark rule correction items as reviewed."""
    scans_col = get_scans_col()
    scan = await scans_col.find_one({"$or": [{"scan_id": scan_id}, {"scanId": scan_id}]})
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found.")
    verify_scan_access(scan, current_user)

    update_fields = {"updated_at": datetime.now(timezone.utc)}
    if "notes" in payload:
        update_fields["reviewer_notes"] = str(payload["notes"] or "")
    if "reviewed_rule_ids" in payload:
        update_fields["reviewed_rule_ids"] = list(payload["reviewed_rule_ids"] or [])

    await scans_col.update_one({"_id": scan["_id"]}, {"$set": update_fields})
    return {"message": "Scan notes and review status updated successfully"}


@router.get("/{scan_id}")
async def get_scan_by_id(
    scan_id: str,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Retrieve a single scan record with ownership verification."""
    scans_col = get_scans_col()
    scan = await scans_col.find_one({"$or": [{"scan_id": scan_id}, {"scanId": scan_id}]})

    if not scan:
        try:
            report = storage.load_report(scan_id)
            return {"scan_id": scan_id, "report_data": report.model_dump()}
        except storage.NotFound:
            raise HTTPException(status_code=404, detail="Scan not found.")

    verify_scan_access(scan, current_user)
    scan["_id"] = str(scan["_id"])
    for dt_key in ("created_at", "createdAt", "screened_at", "screenedAt", "updated_at"):
        if isinstance(scan.get(dt_key), datetime):
            scan[dt_key] = scan[dt_key].isoformat()

    # Attach full report data if available on disk
    try:
        report = storage.load_report(scan_id)
        scan["report_data"] = report.model_dump()
    except Exception:
        pass

    return scan


@router.post("/{scan_id}/persist")
async def retry_save_scan(
    scan_id: str,
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Safely persist or re-persist an existing scan result to MongoDB without re-running OCR."""
    try:
        report = storage.load_report(scan_id)
    except storage.NotFound:
        raise HTTPException(status_code=404, detail="Scan report not found in storage.")

    scans_col = get_scans_col()
    existing = await scans_col.find_one({"$or": [{"scan_id": scan_id}, {"scanId": scan_id}]})
    if existing:
        verify_scan_access(existing, current_user)

    scan_doc = await save_scan_to_mongodb(report, current_user)
    scan_doc["_id"] = str(scan_doc.get("_id", scan_id))
    for dt_key in ("created_at", "createdAt", "screened_at", "screenedAt", "updated_at"):
        if isinstance(scan_doc.get(dt_key), datetime):
            scan_doc[dt_key] = scan_doc[dt_key].isoformat()
    return {"message": "Scan successfully saved to MongoDB", "scan": scan_doc}
