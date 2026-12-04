"""Give every account of THIS COPY the development password, so the demonstration's own passwords are not needed.

Run by load_data.ps1 from the repository's backend/ folder, with DATABASE_URL, ENVIRONMENT=development and
OVULITE_DEV_PASSWORD set. It changes only the database DATABASE_URL names.
"""
import os
import sys

sys.path.insert(0, os.getcwd())

from sqlalchemy import text  # noqa: E402

from app.auth.security import hash_password  # noqa: E402
from app.database import SessionLocal  # noqa: E402

if os.environ.get("ENVIRONMENT") != "development":
    sys.exit("Refused: run this only with ENVIRONMENT=development, on a copy.")

db = SessionLocal()
try:
    changed = db.execute(
        text(
            "UPDATE users SET password_hash = :h, failed_login_count = 0, locked_until = NULL, "
            "must_change_password = false"
        ),
        {"h": hash_password(os.environ["OVULITE_DEV_PASSWORD"])},
    ).rowcount
    db.commit()
    rows = db.execute(text("SELECT username, role, active FROM users ORDER BY role, username")).all()
finally:
    db.close()

print(f"{changed} accounts now sign in with the development password:")
for username, role, active in rows:
    print(f"  {username:<20} {role:<22} {'active' if active else 'not active'}")
