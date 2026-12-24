"""FastAPI dependencies for authentication and role-based access control (RBAC)."""
from __future__ import annotations

import logging
from typing import Callable, Optional
from bson import ObjectId
from fastapi import Cookie, Depends, Header, HTTPException, status
from app.auth.schemas import AccountStatus, UserResponse, UserRole
from app.auth.security import decode_access_token
from app.db import get_users_col

log = logging.getLogger(__name__)


def _extract_token(
    authorization: Optional[str] = Header(None),
    access_token: Optional[str] = Cookie(None),
) -> Optional[str]:
    """Extract token from Authorization header or HttpOnly cookie."""
    if authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1]
    if access_token:
        return access_token
    return None


async def get_current_user(
    token: Optional[str] = Depends(_extract_token),
) -> dict:
    """Dependency to retrieve and validate the authenticated user from MongoDB."""
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(token)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    users_col = get_users_col()
    try:
        user = await users_col.find_one({"_id": ObjectId(user_id)})
    except Exception:
        user = await users_col.find_one({"_id": user_id})

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Enforce account status check
    account_status = user.get("account_status", AccountStatus.ACTIVE.value)
    if account_status == AccountStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is pending administrator approval.",
        )
    if account_status == AccountStatus.DISABLED.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Please contact an administrator.",
        )

    return user


async def get_optional_current_user(
    token: Optional[str] = Depends(_extract_token),
) -> Optional[dict]:
    """Dependency that returns the user if valid, or None if unauthenticated."""
    if not token:
        return None
    try:
        return await get_current_user(token)
    except HTTPException:
        return None


def require_role(*allowed_roles: UserRole) -> Callable:
    """Dependency factory to require specific role(s)."""
    allowed_values = {r.value if isinstance(r, UserRole) else str(r) for r in allowed_roles}

    async def role_checker(current_user: dict = Depends(get_current_user)) -> dict:
        user_role = current_user.get("role")
        if user_role not in allowed_values:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied. Requires one of roles: {', '.join(allowed_values)}.",
            )
        return current_user

    return role_checker


# Convenient role dependencies
require_admin = require_role(UserRole.ADMIN)
require_officer = require_role(UserRole.OFFICER, UserRole.ADMIN)
require_manufacturer = require_role(UserRole.MANUFACTURER, UserRole.ADMIN)
require_retailer = require_role(UserRole.RETAILER, UserRole.ADMIN)


def user_doc_to_response(doc: dict) -> UserResponse:
    """Convert MongoDB user document to public UserResponse schema (no password hashes!)."""
    return UserResponse(
        id=str(doc["_id"]),
        name=doc["name"],
        email=doc["email"],
        role=UserRole(doc["role"]),
        organization_name=doc.get("organization_name"),
        phone=doc.get("phone"),
        account_status=AccountStatus(doc.get("account_status", AccountStatus.ACTIVE.value)),
        created_at=doc["created_at"],
        last_login_at=doc.get("last_login_at"),
    )
