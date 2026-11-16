"""
Import OVULITE_DATASETS/ into the PostgreSQL schema.

Three modes, from safest to least safe:

    # 1. Offline dry run: no database is opened. Plans and validates every row, writes the report.
    python scripts/import_ovulite_datasets.py

    # 2. Database dry run: applies the plan in a transaction against an existing, migrated database,
    #    counts what would be inserted or already exists, then rolls back.
    python scripts/import_ovulite_datasets.py --database-url "$DATABASE_URL"

    # 3. Commit: the same, but the transaction is committed. PostgreSQL only.
    python scripts/import_ovulite_datasets.py --database-url "$DATABASE_URL" --commit

The importer never creates a database, tables or an organization; run ``alembic upgrade head`` first. Re-running
it inserts nothing that is already there. Existing values are never overwritten; ``--fill-missing`` fills only
columns that are empty in the database. Reports go to OVULITE_DATASETS/_audit/ unless --report-dir is given.
"""

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# This script opens only the database given by --database-url. Importing the models still builds the app's engine,
# which needs an address; an in-memory one is never connected to, so the offline dry run needs no configuration.
os.environ.setdefault("DATABASE_URL", "sqlite://")

from sqlalchemy import create_engine, inspect, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.models import Organization  # noqa: E402
from app.services.dataset_import import (  # noqa: E402
    TABLES, apply_plan, build_plan, build_report, render_markdown, validate_plan,
)

ROOT = Path(__file__).resolve().parents[2]


def expected_head() -> str:
    """The newest migration in backend/alembic. Read from the migrations, not written here: a fixed name stopped this
    importer, and the CI database build, at the first migration after it (019, 11 November 2026)."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    config = Config()
    # The backend folder holding this script: <repository>/backend here, /app in the demo container (DEC-107).
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
    return ScriptDirectory.from_config(config).get_current_head()


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--datasets", type=Path, default=ROOT / "OVULITE_DATASETS", help="dataset directory")
    parser.add_argument("--database-url", help="database to dry-run or commit against; omit for an offline dry run")
    parser.add_argument("--organization-slug", default="ovulite-default")
    parser.add_argument("--commit", action="store_true", help="commit the transaction (PostgreSQL only)")
    parser.add_argument("--fill-missing", action="store_true",
                        help="on rows that already exist, fill columns that are empty; never overwrite a value")
    parser.add_argument("--report-dir", type=Path, help="where to write the report (default: <datasets>/_audit)")
    return parser.parse_args(argv)


def check_database(engine):
    """Refuse to run against a database that is not migrated, rather than creating anything in it."""
    tables = set(inspect(engine).get_table_names())
    missing = [name for name, _, _ in TABLES if name not in tables]
    if missing:
        raise SystemExit(f"The database has no {', '.join(missing)} table(s). Run `alembic upgrade head` first.")
    if "alembic_version" in tables:
        with engine.connect() as connection:
            heads = [row[0] for row in connection.execute(text("SELECT version_num FROM alembic_version"))]
        expected = expected_head()
        if expected not in heads:
            raise SystemExit(f"Database is at migration {heads}, expected {expected}. Run `alembic upgrade head`.")


def main(argv=None) -> int:
    args = parse_args(argv)
    if not args.datasets.is_dir():
        raise SystemExit(f"Dataset directory not found: {args.datasets}")
    if args.commit and not args.database_url:
        raise SystemExit("--commit needs --database-url.")

    plan = build_plan(args.datasets)
    validation = validate_plan(plan)
    result = database = organization = None
    mode = "offline"

    if args.database_url:
        url = make_url(args.database_url)
        if args.commit and not url.drivername.startswith("postgresql"):
            raise SystemExit(f"Refusing to commit to {url.drivername}: the import targets PostgreSQL.")
        if validation["errors"]:
            raise SystemExit(f"The plan has {len(validation['errors'])} validation errors; run offline to see them.")
        database = url.render_as_string(hide_password=True)
        engine = create_engine(url)
        check_database(engine)
        session = sessionmaker(bind=engine, autoflush=False)()
        try:
            org = session.query(Organization).filter_by(slug=args.organization_slug).with_for_update().first()
            if org is None:
                raise SystemExit(f"No organization with slug '{args.organization_slug}'. The importer does not create one.")
            organization = f"{org.name} ({org.slug}, id {org.organization_id})"
            result = apply_plan(plan, session, org.organization_id, fill_missing=args.fill_missing)
            if args.commit:
                session.commit()
                mode = "commit"
            else:
                session.rollback()
                mode = "database-dry-run"
        except BaseException:
            session.rollback()
            raise
        finally:
            session.close()
            engine.dispose()

    report = build_report(plan, validation, mode, result, database, organization)
    report_dir = args.report_dir or args.datasets / "_audit"
    report_dir.mkdir(parents=True, exist_ok=True)
    stem = {"offline": "import_dry_run_report", "database-dry-run": "import_db_dry_run_report",
            "commit": f"import_commit_report_{datetime.now():%Y%m%d_%H%M%S}"}[mode]
    (report_dir / f"{stem}.md").write_text(render_markdown(report), encoding="utf-8")
    (report_dir / f"{stem}.json").write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str),
                                             encoding="utf-8")

    print(f"{mode}: {len(validation['errors'])} errors, {len(validation['warnings'])} warnings")
    for table, counts in report["tables"].items():
        print(f"  {table:30} " + "  ".join(f"{k}={v}" for k, v in counts.items()))
    print(f"Report: {report_dir / (stem + '.md')}")
    return 1 if validation["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
