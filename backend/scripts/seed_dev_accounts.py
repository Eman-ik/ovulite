"""
Add the development logins to the database named by DATABASE_URL. Replaces seed_admin.py and seed_roles_local.py.

    cd backend
    ENVIRONMENT=development DATABASE_URL="postgresql://..." ./venv/Scripts/python.exe scripts/seed_dev_accounts.py

The database must already be migrated (``alembic upgrade head``). Re-running adds only what is missing and never
changes an existing account. Refused when ENVIRONMENT=production: the password is published in this repository.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import func  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.api.auth import ensure_default_admin, ensure_default_organization  # noqa: E402
from app.auth.security import ENVIRONMENT, hash_password  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import User  # noqa: E402

PASSWORD = "ovulite2026"
ACCOUNTS = (
    ("lab_tech", "embryologist", "Lab Technician"),
    ("et_tech", "et team", "ET Technician"),
    ("test_vet", "veterinarian", "Test Veterinarian"),
    ("researcher", "researcher", "Researcher"),
    ("test_viewer", "viewer", "Test Viewer"),
)


def seed(db: Session) -> list[str]:
    """Create whichever development logins are missing and return their usernames."""
    added = ["admin"] if ensure_default_admin(db) else []
    organization = ensure_default_organization(db)
    password_hash = hash_password(PASSWORD)
    for username, role, full_name in ACCOUNTS:
        if db.query(User).filter(func.lower(User.username) == username).first() is None:
            db.add(User(organization_id=organization.organization_id, username=username, password_hash=password_hash,
                        role=role, full_name=full_name))
            added.append(username)
    db.commit()
    return added


def main() -> None:
    if ENVIRONMENT == "production":
        raise SystemExit("Refusing to add logins with a published password while ENVIRONMENT=production.")
    db = SessionLocal()
    try:
        added = seed(db)
    finally:
        db.close()
    print(f"Added: {', '.join(added)}" if added else "Nothing to add; every development login already exists.")


if __name__ == "__main__":
    main()
