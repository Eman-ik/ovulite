"""
Add one login per role for the demo stack (docker-compose.demo.yml, scripts/demo.ps1; DEC-107).

    DATABASE_URL=... OVULITE_INITIAL_ADMIN_PASSWORD=... DEMO_STAFF_PASSWORD=... python scripts/seed_demo_accounts.py

The administrator comes from OVULITE_INITIAL_ADMIN_PASSWORD, as in any deployment. The four role accounts share
DEMO_STAFF_PASSWORD, which scripts/demo.ps1 generates into the git-ignored .env.demo; no password is written in this
repository, so this runs with ENVIRONMENT=production. Re-running adds only what is missing and never changes an
existing account.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import func  # noqa: E402

from app.api.auth import ensure_default_admin, ensure_default_organization  # noqa: E402
from app.auth.security import hash_password  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import User  # noqa: E402

ACCOUNTS = (
    ("demo_lab", "embryologist", "Demo Embryologist"),
    ("demo_vet", "veterinarian", "Demo Veterinarian"),
    ("demo_research", "researcher", "Demo Researcher"),
    ("demo_viewer", "viewer", "Demo Prospective Client"),
)


def main() -> None:
    # The viewer is an outsider: their password is never the staff's (owner, 25 November).
    staff, viewer = os.getenv("DEMO_STAFF_PASSWORD") or "", os.getenv("DEMO_VIEWER_PASSWORD") or ""
    if len(staff) < 10 or len(viewer) < 10:
        raise SystemExit("DEMO_STAFF_PASSWORD and DEMO_VIEWER_PASSWORD must be set, 10 characters or more (SRS FR1.9).")
    if staff == viewer:
        raise SystemExit("DEMO_VIEWER_PASSWORD must not be the staff's.")
    db = SessionLocal()
    try:
        added = ["admin"] if ensure_default_admin(db) else []
        organization = ensure_default_organization(db)
        hashes = {"viewer": hash_password(viewer)}
        staff_hash = hash_password(staff)
        for username, role, full_name in ACCOUNTS:
            if db.query(User).filter(func.lower(User.username) == username).first() is None:
                db.add(User(organization_id=organization.organization_id, username=username,
                            password_hash=hashes.get(role, staff_hash), role=role, full_name=full_name,
                            email=f"{username}@ovulite-demo.local"))
                added.append(username)
        db.commit()
    finally:
        db.close()
    print(f"Added: {', '.join(added)}" if added else "Every demo login already exists.")


if __name__ == "__main__":
    main()
