"""
Load the literature assistant's licensed starter collection into the organization (SRS FR9.10; DEC-107 step 13).

    DATABASE_URL=... ENVIRONMENT=... python scripts/seed_literature.py

The 60 papers in resources/literature_seed/manifest.json, each with its licence and checksum, go into OVULITE's one
organization. Every deployment that offers the assistant runs this (scripts/demo.ps1 does on `up` and `reset`).
Re-running adds only what is missing and changes nothing already there; the same as "Load the licensed starter
collection" on the Research Assistant page.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.api.auth import ensure_default_organization  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.services.literature_seed import seed_corpus  # noqa: E402

LOADED_BY = "starter collection"


def main() -> None:
    db = SessionLocal()
    try:
        organization = ensure_default_organization(db)
        result = seed_corpus(db, organization.organization_id, LOADED_BY)
        print(f"Literature collection: {result['inserted']} papers added, {result['total']} in all.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
