"""Pydantic schemas for authentication and user management."""
from __future__ import annotations

import re
from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, EmailStr, Field, field_validator


class UserRole(str, Enum):
    ADMIN = "admin"
    OFFICER = "officer"
    MANUFACTURER = "manufacturer"
    RETAILER = "retailer"


class AccountStatus(str, Enum):
    PENDING = "pending"
    ACTIVE = "active"
    DISABLED = "disabled"


class SignupRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100, description="Full name")
    email: EmailStr = Field(..., description="Valid work/business email")
    password: str = Field(..., min_length=8, max_length=128, description="Strong password (min 8 chars)")
    confirm_password: str = Field(..., description="Confirmation password")
    organization_name: Optional[str] = Field(None, max_length=150, description="Organization or business name")
    phone: Optional[str] = Field(None, max_length=20, description="Contact phone number")
    role: UserRole = Field(..., description="Target role (manufacturer, retailer, or officer)")
    terms_accepted: bool = Field(..., description="Agreement to Terms and Conditions")

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()

    @field_validator("name")
    @classmethod
    def sanitize_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Name cannot be empty")
        return cleaned

    @field_validator("role")
    @classmethod
    def restrict_public_roles(cls, v: UserRole) -> UserRole:
        if v == UserRole.ADMIN:
            raise ValueError("Admin accounts cannot be created via public registration.")
        return v

    @field_validator("terms_accepted")
    @classmethod
    def require_terms(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must accept the terms and conditions.")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)
    remember_me: Optional[bool] = False

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    role: UserRole
    organization_name: Optional[str] = None
    phone: Optional[str] = None
    account_status: AccountStatus
    created_at: datetime
    last_login_at: Optional[datetime] = None


class AuthTokenResponse(BaseModel):
    token: str
    token_type: str = "bearer"
    user: UserResponse
    message: Optional[str] = None


class UserStatusUpdateRequest(BaseModel):
    status: AccountStatus


class UserRoleUpdateRequest(BaseModel):
    role: UserRole
