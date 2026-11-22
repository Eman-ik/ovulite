"""Write the pregnancy model's training rows from the database as a CSV (SRS FR2.47, FR5.16; Phase 6).

    cd backend
    ENVIRONMENT=development DATABASE_URL=... ./venv/Scripts/python.exe scripts/export_training_set.py --out ../.work/training_from_db.csv

Voided records are left out by the data layer; the file holds real records, so it is written where the caller says
(keep it out of git). Train a candidate from it with `python -m ml.run_training --csv <file>` only with the owner's
go-ahead, and name the model to serve with OVULITE_PREDICTION_MODEL: a new folder in ml/artifacts/ is otherwise
served as the newest.
"""
import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import SessionLocal  # noqa: E402
from app.models.organization import Organization  # noqa: E402
from app.services.training_export import COLUMNS, training_rows  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", required=True, help="Where to write the CSV (outside git)")
    args = parser.parse_args()
    db = SessionLocal()
    try:
        organization = db.query(Organization).order_by(Organization.organization_id).first()
        if organization is None:
            print("No organization in this database.")
            return 1
        rows = training_rows(db, organization.organization_id)
    finally:
        db.close()
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} transfers written to {args.out} (voided records left out)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
