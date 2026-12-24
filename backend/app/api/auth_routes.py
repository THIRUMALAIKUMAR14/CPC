"""Authentication API endpoints: Signup, Login, Logout, and Current User profile."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from app.auth.dependencies import get_current_user, user_doc_to_response
from app.auth.schemas import (
    AccountStatus,
    AuthTokenResponse,
    LoginRequest,
    SignupRequest,
    UserResponse,
    UserRole,
)
from app.auth.security import create_access_token, hash_password, login_limiter, verify_password
from app.config import get_settings
from app.db import get_users_col

log = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/signup", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def signup(req: SignupRequest, response: Response) -> AuthTokenResponse:
    """Register a new user account.
    
    Public signup is permitted for Manufacturer/Importer and Retailer roles.
    Legal Metrology Officer registrations are held in 'pending' status for Admin approval.
    Admin accounts cannot be registered publicly.
    """
    if req.password != req.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Passwords do not match.",
        )

    users_col = get_users_col()
    existing = await users_col.find_one({"email": req.email})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    # Officer accounts start as pending for administrative review
    if req.role == UserRole.OFFICER:
        account_status = AccountStatus.PENDING.value
        status_message = "Your Legal Metrology Officer application has been registered and is pending approval by an administrator."
    else:
        account_status = AccountStatus.ACTIVE.value
        status_message = "Account created successfully."

    now = datetime.now(timezone.utc)
    hashed_pwd = hash_password(req.password)

    user_doc = {
        "name": req.name,
        "email": req.email,
        "password_hash": hashed_pwd,
        "role": req.role.value,
        "organization_name": req.organization_name.strip() if req.organization_name else None,
        "phone": req.phone.strip() if req.phone else None,
        "account_status": account_status,
        "created_at": now,
        "updated_at": now,
        "last_login_at": None,
    }

    insert_result = await users_col.insert_one(user_doc)
    user_doc["_id"] = insert_result.inserted_id

    # If pending, don't issue an active login token yet
    if account_status == AccountStatus.PENDING.value:
        return AuthTokenResponse(
            token="",
            token_type="bearer",
            user=user_doc_to_response(user_doc),
            message=status_message,
        )

    # Generate token for active account
    token = create_access_token({"sub": str(user_doc["_id"]), "role": user_doc["role"], "email": user_doc["email"]})
    settings = get_settings()
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.jwt_access_token_expire_minutes * 60,
    )

    return AuthTokenResponse(
        token=token,
        token_type="bearer",
        user=user_doc_to_response(user_doc),
        message=status_message,
    )


@router.post("/login", response_model=AuthTokenResponse)
async def login(req: LoginRequest, request: Request, response: Response) -> AuthTokenResponse:
    """Authenticate user with email and password with rate-limiting protection."""
    # Check rate limiter for this email/IP
    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"{req.email}:{client_ip}"
    locked, remaining_secs = login_limiter.is_locked(rate_key)
    if locked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Please wait {remaining_secs} seconds before trying again.",
        )

    users_col = get_users_col()
    user = await users_col.find_one({"email": req.email})

    if not user or not verify_password(req.password, user.get("password_hash", "")):
        login_limiter.record_failure(rate_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    # Check status
    account_status = user.get("account_status", AccountStatus.ACTIVE.value)
    if account_status == AccountStatus.PENDING.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account is pending administrator approval. Please wait for verification.",
        )
    if account_status == AccountStatus.DISABLED.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been deactivated. Please contact an administrator.",
        )

    # Login succeeded; reset rate limiter
    login_limiter.reset(rate_key)

    now = datetime.now(timezone.utc)
    await users_col.update_one({"_id": user["_id"]}, {"$set": {"last_login_at": now}})
    user["last_login_at"] = now

    token = create_access_token({"sub": str(user["_id"]), "role": user["role"], "email": user["email"]})
    settings = get_settings()
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.jwt_access_token_expire_minutes * 60 if not req.remember_me else 7 * 24 * 3600,
    )

    return AuthTokenResponse(
        token=token,
        token_type="bearer",
        user=user_doc_to_response(user),
        message="Login successful.",
    )


@router.post("/logout")
async def logout(response: Response) -> dict:
    """Clear session authentication cookie."""
    response.delete_cookie(key="access_token")
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: dict = Depends(get_current_user)) -> UserResponse:
    """Retrieve the profile and role of the currently authenticated user."""
    return user_doc_to_response(current_user)
