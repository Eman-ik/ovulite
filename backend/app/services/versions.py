"""Record versions: a save made from an older version is refused (SRS REL-8, AT-38; migration 028, DEC-100).

Every record people edit carries ``version`` (``VersionedMixin``), raised by each change. An editor sends the version it
read as ``?version=``; when the record has changed since, the save is refused (409) with who changed it and when, from
the audit trail, so neither person's change is lost without their knowing. The screens send it; a client that does not
is still covered for two saves at the same moment, which the database refuses (``StaleDataError``, also 409).
"""
from datetime import datetime
from typing import Optional

from fastapi import HTTPException, Query

EXPECTED_VERSION = Query(None, ge=1, description="The version of the record you read (SRS REL-8): a save over a newer "
                                                 "version is refused with who changed it and when.")
CHANGED_SINCE_READ = "changed_since_read"
STALE_MESSAGE = ("This record was changed by someone else while you were saving it. Open it again to see the change, "
                 "then save yours.")


def _key(record) -> int:
    return getattr(record, record.__table__.primary_key.columns.values()[0].name)


def last_change(db, record) -> tuple[Optional[str], Optional[datetime]]:
    """Who last changed the record and when, from the audit trail; for a record with none, its own update time."""
    from app.models.audit_event import RECORD_CREATED, RECORD_UPDATED, AuditEvent
    from app.services.audit import AUDITED_TABLES

    row = (db.query(AuditEvent.actor_label, AuditEvent.occurred_at)
           .filter(AuditEvent.organization_id == record.organization_id,
                   AuditEvent.target_type == AUDITED_TABLES.get(record.__tablename__),
                   AuditEvent.target_id == str(_key(record)),
                   AuditEvent.event_type.in_((RECORD_UPDATED, RECORD_CREATED)))
           .order_by(AuditEvent.occurred_at.desc(), AuditEvent.audit_id.desc()).first())
    if row is not None:
        return row.actor_label, row.occurred_at
    return None, getattr(record, "updated_at", None)


def check_version(db, record, expected: Optional[int]) -> None:
    """Refuse (409) a save made from a version older than the record's, naming who changed it and when."""
    if expected is None or expected == record.version:
        return
    who, when = last_change(db, record)
    at = when.isoformat(sep=" ", timespec="minutes") if when else "a time not recorded"
    raise HTTPException(409, detail={
        "code": CHANGED_SINCE_READ, "changed_by": who, "changed_at": when.isoformat() if when else None,
        "version": record.version,
        "message": f"Changed by {who or 'someone else'} at {at}, after you opened it (you have version {expected}, the "
                   f"record is now at version {record.version}). Open it again to see the change, then save yours.",
    })
