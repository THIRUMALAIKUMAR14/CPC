"""MongoDB database connection and collection helpers."""
from __future__ import annotations

import logging
from typing import Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from app.config import get_settings

log = logging.getLogger(__name__)

_client: Optional[AsyncIOMotorClient] = None
_db: Optional[AsyncIOMotorDatabase] = None


def get_client() -> AsyncIOMotorClient:
    global _client
    if _client is None:
        settings = get_settings()
        _client = AsyncIOMotorClient(settings.mongodb_uri, serverSelectionTimeoutMS=5000)
    return _client


def get_db() -> AsyncIOMotorDatabase:
    global _db
    if _db is None:
        client = get_client()
        settings = get_settings()
        _db = client[settings.mongodb_db_name]
    return _db


def get_users_col():
    return get_db()["users"]


def get_scans_col():
    return get_db()["scans"]


def get_batches_col():
    return get_db()["batches"]


async def init_db() -> None:
    """Initialize MongoDB collections and unique indexes."""
    try:
        users = get_users_col()
        scans = get_scans_col()
        batches = get_batches_col()

        # Unique email constraint (case-insensitive indexing recommended or lowercased on insert)
        await users.create_index("email", unique=True)
        await users.create_index("role")
        await users.create_index("account_status")

        # Scans indexes
        await scans.create_index("scan_id", unique=True)
        await scans.create_index("user_id")
        await scans.create_index("screening_type")
        await scans.create_index("batch_id")
        await scans.create_index([("created_at", -1)])

        # Batches indexes
        await batches.create_index("batch_id", unique=True)
        await batches.create_index("user_id")
        await batches.create_index([("created_at", -1)])

        log.info("MongoDB indexes verified successfully.")
    except Exception as e:
        log.error("Failed to initialize MongoDB indexes: %s", e)


async def close_db() -> None:
    global _client, _db
    if _client:
        _client.close()
        _client = None
        _db = None
        log.info("MongoDB connection closed.")
