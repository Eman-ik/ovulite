"""Values chosen from a controlled list (SRS FR2.12; Phase 4a, migration 045).

A culture medium (an IVM batch's medium, an IVF batch's culture and fertilization media) and a sire's semen supplier
must be an active entry of their list when they are set or changed; the stored value takes the list's spelling. A value
recorded before the list existed is on it (the migration copied them). On an edit, a value the record already holds
is left as it is, so a record whose entry was retired later can still be edited in its other fields.
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.controlled_list import ControlledListItem

LABELS = {"culture_medium": "culture media", "semen_supplier": "semen suppliers", "breed": "breeds"}
# The fields each list controls, by the record that holds them.
FIELDS = {"ivm": {"medium": "culture_medium"},
          "ivf": {"culture_media": "culture_medium", "fertilization_medium": "culture_medium"},
          "sire": {"semen_supplier": "semen_supplier"},
          "order": {"donor_breed": "breed", "sire_breed": "breed", "recipient_breed": "breed"}}


def checked(db: Session, organization_id: int, list_name: str, value: Optional[str]) -> Optional[str]:
    """The list's own spelling of `value`, or 422 when it is not an active entry. A blank value stays blank."""
    if value is None or not str(value).strip():
        return None
    item = (db.query(ControlledListItem)
            .filter(ControlledListItem.organization_id == organization_id, ControlledListItem.list_name == list_name,
                    func.lower(ControlledListItem.name) == str(value).strip().lower(),
                    ControlledListItem.active.is_(True)).first())
    if item is None:
        how = ("a breed the client brings is added with + New breed on the order" if list_name == "breed"
               else "an administrator or the laboratory adds it there first")
        raise HTTPException(status_code=422, detail=f"'{str(value).strip()}' is not on the list of {LABELS[list_name]}; "
                                                    f"{how} (SRS FR2.12).")
    return item.name


def check_values(db: Session, organization_id: int, kind: str, values: dict, record: object = None) -> dict:
    """Every controlled field of `kind` among `values`, checked and spelled as its list does (in place).

    With `record` (an edit), a value equal to what the record holds is not checked again: it was valid when saved.
    """
    for field, list_name in FIELDS[kind].items():
        if field in values and record is not None and values[field] == getattr(record, field, None):
            continue
        if field in values:
            values[field] = checked(db, organization_id, list_name, values[field])
    return values
