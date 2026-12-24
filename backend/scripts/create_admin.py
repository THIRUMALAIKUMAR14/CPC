"""CLI tool to create or update an administrator account securely.

Usage:
    python backend/scripts/create_admin.py --email admin@example.com --password SecretPassword123 --name "System Administrator"
    or run interactively:
    python backend/scripts/create_admin.py
"""
import argparse
import asyncio
import getpass
import sys
from datetime import datetime, timezone
from pathlib import Path

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from motor.motor_asyncio import AsyncIOMotorClient
from app.auth.security import hash_password
from app.config import get_settings


async def main():
    parser = argparse.ArgumentParser(description="Create or promote an administrator user.")
    parser.add_argument("--name", help="Admin's full name")
    parser.add_argument("--email", help="Admin's email address")
    parser.add_argument("--password", help="Admin password")
    args = parser.parse_args()

    name = args.name or input("Admin Full Name [System Admin]: ").strip() or "System Admin"
    email = args.email or input("Admin Email: ").strip()
    if not email or "@" not in email:
        print("Error: Valid email address is required.", file=sys.stderr)
        sys.exit(1)
    email = email.lower()

    password = args.password
    if not password:
        password = getpass.getpass("Admin Password (min 8 characters): ")
        password_confirm = getpass.getpass("Confirm Admin Password: ")
        if password != password_confirm:
            print("Error: Passwords do not match.", file=sys.stderr)
            sys.exit(1)

    if len(password) < 8:
        print("Error: Password must be at least 8 characters long.", file=sys.stderr)
        sys.exit(1)

    settings = get_settings()
    client = AsyncIOMotorClient(settings.mongodb_uri)
    db = client[settings.mongodb_db_name]
    users_col = db["users"]

    now = datetime.now(timezone.utc)
    hashed_pwd = hash_password(password)

    existing = await users_col.find_one({"email": email})
    if existing:
        print(f"User '{email}' already exists. Updating to role 'admin' and active status...")
        await users_col.update_one(
            {"_id": existing["_id"]},
            {
                "$set": {
                    "name": name,
                    "password_hash": hashed_pwd,
                    "role": "admin",
                    "account_status": "active",
                    "updated_at": now,
                }
            },
        )
        print(f"Success: User '{email}' successfully promoted/updated to Admin.")
    else:
        user_doc = {
            "name": name,
            "email": email,
            "password_hash": hashed_pwd,
            "role": "admin",
            "organization_name": "Legal Metrology Department",
            "phone": None,
            "account_status": "active",
            "created_at": now,
            "updated_at": now,
            "last_login_at": None,
        }
        res = await users_col.insert_one(user_doc)
        print(f"Success: Admin created with ID {res.inserted_id} for email '{email}'.")

    client.close()


if __name__ == "__main__":
    asyncio.run(main())
