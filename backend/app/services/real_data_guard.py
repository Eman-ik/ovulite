"""Refuse to mix demo or legacy-loaded rows into a database that holds real imported records.

A real import is a committed intake batch classified as real: the dataset importer and the mapped CSV intake both
write one. Demo seeding invents values around existing records (oocyte counts, recipient profiles, calvings,
predictions) and the legacy loaders read stale exports of the workbook. Either would sit beside the imported records
with nothing to tell the two apart, so both stop here instead.
"""

from sqlalchemy import inspect, text

REAL_SOURCE_TYPES = ("real_internal", "external_collaboration", "public_dataset")
_COUNT = ("SELECT count(*) FROM intake_batches WHERE status = 'committed' AND source_type IN "
          "('real_internal', 'external_collaboration', 'public_dataset')")


class RealDataPresent(RuntimeError):
    pass


def real_import_count(connection) -> int:
    """Committed real intake batches. Takes a SQLAlchemy Session or Connection, or a psycopg2 connection."""
    if hasattr(connection, "cursor") and not hasattr(connection, "get_bind"):
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regclass('public.intake_batches') IS NOT NULL")
            if not cursor.fetchone()[0]:
                return 0
            cursor.execute(_COUNT)
            return cursor.fetchone()[0]
    bind = connection.get_bind() if hasattr(connection, "get_bind") else connection
    if not inspect(bind).has_table("intake_batches"):
        return 0
    return connection.execute(text(_COUNT)).scalar() or 0


def refuse_if_real_data(connection, action: str) -> None:
    count = real_import_count(connection)
    if count:
        raise RealDataPresent(
            f"{action} refused: this database holds {count} committed real import batch(es). It would mix "
            "invented or stale rows into real records. Use a separate database.")
