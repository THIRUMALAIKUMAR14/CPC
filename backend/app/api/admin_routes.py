"""Admin API endpoints for user management and system-wide monitoring."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.auth.dependencies import require_admin, user_doc_to_response
from app.auth.schemas import (
    AccountStatus,
    UserResponse,
    UserRole,
    UserRoleUpdateRequest,
    UserStatusUpdateRequest,
)
from app.db import get_scans_col, get_users_col

log = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin"], dependencies=[Depends(require_admin)])


@router.get("/users", response_model=list[UserResponse])
async def list_users(
    role: Optional[str] = Query(None, description="Filter by role"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by account status"),
    search: Optional[str] = Query(None, description="Search name, email or organization"),
) -> list[UserResponse]:
    """List all registered users with optional filtering."""
    query: dict = {}
    if role:
        query["role"] = role
    if status_filter:
        query["account_status"] = status_filter
    if search:
        regex = {"$regex": search, "$options": "i"}
        query["$or"] = [{"name": regex}, {"email": regex}, {"organization_name": regex}]

    users_col = get_users_col()
    cursor = users_col.find(query).sort("created_at", -1)
    users = await cursor.to_list(length=500)
    return [user_doc_to_response(u) for u in users]


@router.patch("/users/{user_id}/status", response_model=UserResponse)
async def update_user_status(
    user_id: str,
    req: UserStatusUpdateRequest,
    current_admin: dict = Depends(require_admin),
) -> UserResponse:
    """Activate, deactivate, or set pending status for a user account."""
    if str(current_admin["_id"]) == user_id and req.status != AccountStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admin cannot deactivate their own active account.",
        )

    users_col = get_users_col()
    try:
        oid = ObjectId(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user ID format.")

    now = datetime.now(timezone.utc)
    result = await users_col.find_one_and_update(
        {"_id": oid},
        {"$set": {"account_status": req.status.value, "updated_at": now}},
        return_document=True,
    )

    if not result:
        raise HTTPException(status_code=404, detail="User not found.")

    return user_doc_to_response(result)


@router.patch("/users/{user_id}/role", response_model=UserResponse)
async def update_user_role(
    user_id: str,
    req: UserRoleUpdateRequest,
    current_admin: dict = Depends(require_admin),
) -> UserResponse:
    """Change the assigned role of a user (Admin only)."""
    if str(current_admin["_id"]) == user_id and req.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Admin cannot revoke their own admin role.",
        )

    users_col = get_users_col()
    try:
        oid = ObjectId(user_id)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid user ID format.")

    now = datetime.now(timezone.utc)
    result = await users_col.find_one_and_update(
        {"_id": oid},
        {"$set": {"role": req.role.value, "updated_at": now}},
        return_document=True,
    )

    if not result:
        raise HTTPException(status_code=404, detail="User not found.")

    return user_doc_to_response(result)


@router.get("/stats")
async def get_system_stats() -> dict:
    """System-wide summary metrics for administrators."""
    users_col = get_users_col()
    scans_col = get_scans_col()

    total_users = await users_col.count_documents({})
    active_users = await users_col.count_documents({"account_status": "active"})
    pending_officers = await users_col.count_documents({"role": "officer", "account_status": "pending"})
    
    role_counts = {
        "admin": await users_col.count_documents({"role": "admin"}),
        "officer": await users_col.count_documents({"role": "officer"}),
        "manufacturer": await users_col.count_documents({"role": "manufacturer"}),
        "retailer": await users_col.count_documents({"role": "retailer"}),
    }

    total_scans = await scans_col.count_documents({})
    recent_scans_cursor = scans_col.find({}).sort("created_at", -1).limit(10)
    recent_scans = await recent_scans_cursor.to_list(length=10)

    # Clean ObjectIds in recent scans
    cleaned_scans = []
    for s in recent_scans:
        s["_id"] = str(s["_id"])
        if "user_id" in s:
            s["user_id"] = str(s["user_id"])
        cleaned_scans.append(s)

    return {
        "users": {
            "total": total_users,
            "active": active_users,
            "pending_officers": pending_officers,
            "roles": role_counts,
        },
        "scans": {
            "total": total_scans,
            "recent": cleaned_scans,
        },
    }
