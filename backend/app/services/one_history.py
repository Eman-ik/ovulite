"""One history for a renamed operator or merged media lots (SRS FR8.16; migration 053, DEC-144).

A technician renamed on their own record keeps it, because everything refers to the record. When the new name became a
second record (an import, a second spelling), an administrator says it is the same person: that record's work is counted
with the other's, in quality control and in the technicians' comparison, under the other's name. Nothing recorded is
changed, and the link can be taken back. Media lots are the same: a list entry merged into another is counted as it.
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.controlled_list import ControlledListItem
from app.models.technician import Technician


def operators(db: Session, organization_id: int) -> dict[int, Technician]:
    """Every technician's id -> the record their work is counted under (their own, unless linked)."""
    rows = {t.technician_id: t for t in db.query(Technician).filter(Technician.organization_id == organization_id)}
    return {i: rows.get(t.same_person_as_id, t) if t.same_person_as_id else t for i, t in rows.items()}


def media(db: Session, organization_id: int) -> dict[str, str]:
    """Every culture medium as written (lower case) -> the name its batches are counted under."""
    rows = {i.item_id: i for i in db.query(ControlledListItem).filter(
        ControlledListItem.organization_id == organization_id, ControlledListItem.list_name == "culture_medium")}
    return {i.name.strip().lower(): (rows[i.merged_into_id] if i.merged_into_id in rows else i).name for i in rows.values()}


def medium_name(value: Optional[str], names: dict[str, str]) -> Optional[str]:
    text = (value or "").strip()
    return names.get(text.lower(), text) or None


def _reason(text: Optional[str]) -> str:
    reason = (text or "").strip()
    if len(reason) < 3:
        raise HTTPException(422, "Say why the two histories are one (SRS FR8.16).")
    return reason[:300]


def _link(db: Session, record, others, attribute: str, reason_attribute: str, own_id: int, target_id: Optional[int],
          reason: Optional[str], what: str) -> None:
    """Link `record` to the one its history joins, or take the link back (target None). One step only: a target is
    never itself linked, and a record others are linked to is not linked on."""
    if target_id is None:
        setattr(record, attribute, None)
        setattr(record, reason_attribute, None)
        return
    if target_id == own_id:
        raise HTTPException(422, f"Choose another {what}.")
    target = others(target_id)
    if target is None:
        raise HTTPException(422, f"That {what} is not in your organization.")
    if getattr(target, attribute) is not None:
        raise HTTPException(409, f"{target.name} is itself counted with another {what}; choose that one.")
    setattr(record, attribute, target_id)
    setattr(record, reason_attribute, _reason(reason))


def link_operator(db: Session, technician: Technician, target_id: Optional[int], reason: Optional[str]) -> Technician:
    if target_id is not None and db.query(Technician.technician_id).filter(
            Technician.organization_id == technician.organization_id,
            Technician.same_person_as_id == technician.technician_id).first():
        raise HTTPException(409, f"Other records are counted with {technician.name}; take those links back first.")
    _link(db, technician, lambda i: db.query(Technician).filter(
        Technician.technician_id == i, Technician.organization_id == technician.organization_id).first(),
        "same_person_as_id", "same_person_reason", technician.technician_id, target_id, reason, "technician")
    return technician


def merge_item(db: Session, item: ControlledListItem, target_id: Optional[int], reason: Optional[str]) -> ControlledListItem:
    if target_id is not None and db.query(ControlledListItem.item_id).filter(
            ControlledListItem.organization_id == item.organization_id,
            ControlledListItem.merged_into_id == item.item_id).first():
        raise HTTPException(409, f"Other entries are counted with {item.name}; take those links back first.")
    _link(db, item, lambda i: db.query(ControlledListItem).filter(
        ControlledListItem.item_id == i, ControlledListItem.organization_id == item.organization_id,
        ControlledListItem.list_name == item.list_name).first(),
        "merged_into_id", "merged_reason", item.item_id, target_id, reason, "entry")
    return item
