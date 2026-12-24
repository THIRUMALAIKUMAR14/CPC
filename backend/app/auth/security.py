"""Security utilities: password hashing with bcrypt, JWT tokens, and rate limiting."""
from __future__ import annotations

import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

import bcrypt
import jwt
from fastapi import HTTPException, status
from app.config import get_settings

# --- Password Hashing with Bcrypt ---

def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt with salt."""
    salt = bcrypt.gensalt(rounds=12)
    hashed = bcrypt.hashpw(password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Check a plaintext password against the stored bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


# --- JWT Token Management ---

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Create a signed JWT token."""
    settings = get_settings()
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_access_token_expire_minutes)

    to_encode.update({"exp": int(expire.timestamp())})
    encoded_jwt = jwt.encode(to_encode, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return encoded_jwt


def decode_access_token(token: str) -> dict:
    """Decode and validate a signed JWT token."""
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


# --- Rate Limiter for Login Protection ---

class LoginRateLimiter:
    """In-memory rate limiter to protect login endpoints against brute-force attacks."""

    def __init__(self):
        # key -> list of timestamp attempts
        self._attempts: dict[str, list[float]] = defaultdict(list)

    def is_locked(self, identifier: str) -> Tuple[bool, int]:
        """Check if identifier is locked out. Returns (locked: bool, remaining_seconds: int)."""
        settings = get_settings()
        now = time.time()
        window = float(settings.rate_limit_lockout_seconds)
        max_attempts = settings.rate_limit_max_attempts

        # Filter out old attempts
        recent = [t for t in self._attempts[identifier] if now - t < window]
        self._attempts[identifier] = recent

        if len(recent) >= max_attempts:
            oldest = recent[0]
            remaining = int(window - (now - oldest))
            return True, max(1, remaining)
        return False, 0

    def record_failure(self, identifier: str) -> None:
        """Record a failed login attempt."""
        self._attempts[identifier].append(time.time())

    def reset(self, identifier: str) -> None:
        """Clear failed attempts upon successful login."""
        if identifier in self._attempts:
            del self._attempts[identifier]


login_limiter = LoginRateLimiter()
