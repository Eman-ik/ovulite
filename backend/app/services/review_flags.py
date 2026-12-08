"""Review flags' lifecycle (SRS FR2.48, UC-31, §3.12.13; migration 032, DEC-104).

An import records an open question instead of resolving it. Here it becomes a record: a veterinarian or an
administrator records the vet team's answer (Open → Answered); an administrator records the action taken and closes it
(Answered → Closed), or closes it as "not an issue" with a reason. Nothing is closed, merged or reclassified
automatically. Audited (app/services/audit.py).
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.case_metadata import CaseMetadata
from app.models.review_flag import ANSWERED, CLOSED, OPEN, ReviewFlag
from app.models.user import User


def source_key(transfer_id: int, kind: str, detail: str) -> str:
    """The same key migration 032 used when it copied the flags, so a re-import never copies one twice."""
    digest = hashlib.sha1((detail or "").encode("utf-8")).hexdigest()[:16]
    return f"transfer:{transfer_id}|{kind}|{digest}"[:300]


def sync_from_cases(db: Session, organization_id: int) -> int:
    """Copy the import's questions on transfers (case_metadata.data.review_flags) that are not records yet, as Open."""
    known = {k for (k,) in db.query(ReviewFlag.source_key).filter(ReviewFlag.organization_id == organization_id)}
    added = 0
    for transfer_id, data in db.query(CaseMetadata.transfer_id, CaseMetadata.data).filter(
            CaseMetadata.organization_id == organization_id, CaseMetadata.transfer_id.isnot(None)):
        for flag in (data or {}).get("review_flags") or []:
            if not isinstance(flag, dict) or not flag.get("kind"):
                continue
            key = source_key(transfer_id, flag["kind"], flag.get("detail") or "")
            if key in known:
                continue
            known.add(key)
            db.add(ReviewFlag(organization_id=organization_id, record_type="transfer", transfer_id=transfer_id,
                              kind=str(flag["kind"])[:60], detail=flag.get("detail"), source="import",
                              source_key=key, status=OPEN))
            added += 1
    db.flush()
    return added


# SRS FR2.48 (Phase 4b): the record each kind of import question concerns, and the table its key is a row of.
RECORD_OF_KIND = {
    "possible_duplicate_sire": ("sire", "sires"),
    "donor_code_not_one_to_one": ("donor", "donors"),
    "ambiguous_client": ("client", "clients"),
    "client_report_unmatched": ("reported_figure", "reported_figures"),
    "treatment_cycle_unlinked": ("treatment_cycle", None),
    "lab_sheets_disagree": ("lab_sheet", None),
    "order_line_unlinked": ("order_line", "client_order_lines"),  # SRS FR2.59 (Phase 7b)
}
# A value recorded differently names its record by the dataset's key: REC-DZF-113 is a recipient.
RECORD_OF_PREFIX = {"REC": ("recipient", "recipients"), "DON": ("donor", "donors"), "SIR": ("sire", "sires"),
                    "CL": ("client", "clients")}
RECORD_OF_TABLE = {"donors": "donor", "recipients": "recipient", "sires": "sire", "laboratories": "site",
                   "opu_sessions": "opu_session", "ivf_batches": "ivf_batch", "embryos": "embryo",
                   "et_transfers": "transfer", "pregnancy_checks": "pregnancy_check",
                   "calving_records": "calving", "recipient_evaluations": "recipient_evaluation"}
_ON_A_TRANSFER = re.compile(r"\bET-\d{4}\b")


def plan_source_key(kind: str, record_id: str, detail: str) -> str:
    digest = hashlib.sha1((detail or "").encode("utf-8")).hexdigest()[:12]
    return f"import:{kind}|{record_id}|{digest}"[:300]


def sync_from_plan(db: Session, organization_id: int, flags: list[dict], ids: dict) -> int:
    """The import's questions that are not about one transfer (those come through the case metadata), as Open flags
    on the record they concern, once. `ids` maps (table, dataset key) to the row the import wrote or found."""
    known = {k for (k,) in db.query(ReviewFlag.source_key).filter(ReviewFlag.organization_id == organization_id)}
    added = 0
    for flag in flags:
        kind, record_id, detail = flag["kind"], str(flag["record_id"]), flag.get("detail") or ""
        if _ON_A_TRANSFER.search(record_id):
            continue
        key = plan_source_key(kind, record_id, detail)
        if key in known:
            continue
        known.add(key)
        prefix = re.match(r"^[A-Z]+", record_id)
        if flag.get("table"):  # a row of a named table (FR2.45: it breaks a rule a new record must meet)
            record_type, table = RECORD_OF_TABLE.get(flag["table"], flag["table"]), flag["table"]
        else:
            record_type, table = RECORD_OF_KIND.get(kind) or RECORD_OF_PREFIX.get(prefix.group(0) if prefix else "",
                                                                                    ("record", None))
        row_id = ids.get((table, record_id)) if table else None
        db.add(ReviewFlag(organization_id=organization_id, record_type=record_type,
                          record_key=str(row_id) if row_id is not None else record_id[:100], kind=kind,
                          detail=f"{record_id}: {detail}" if row_id is not None else detail, source="import",
                          source_key=key, status=OPEN))
        added += 1
    db.flush()
    return added


def unresolved_per_transfer(db: Session, organization_id: int, transfer_ids) -> dict[int, int]:
    """Flags not yet closed, per transfer."""
    if not transfer_ids:
        return {}
    rows = (db.query(ReviewFlag.transfer_id, func.count(ReviewFlag.flag_id))
            .filter(ReviewFlag.organization_id == organization_id, ReviewFlag.transfer_id.in_(list(transfer_ids)),
                    ReviewFlag.status != CLOSED)
            .group_by(ReviewFlag.transfer_id))
    return {transfer_id: count for transfer_id, count in rows}


def owned(db: Session, user: User, flag_id: int) -> ReviewFlag:
    flag = db.query(ReviewFlag).filter(ReviewFlag.flag_id == flag_id,
                                       ReviewFlag.organization_id == user.organization_id).first()
    if flag is None:
        raise HTTPException(404, "Review flag not found")
    return flag


def _words(text: Optional[str], what: str) -> str:
    text = (text or "").strip()
    if len(text) < 3:
        raise HTTPException(422, f"Write {what}.")
    return text


def answer(db: Session, user: User, flag_id: int, text: str) -> ReviewFlag:
    """Open → Answered: the vet team's answer, as given. An administrator's answer closes the flag in the same step, the
    answer standing as the action taken (the owner, 8 December; DEC-170): only a veterinarian's answer waits for an
    administrator to close it."""
    from app.auth.dependencies import ADMIN_ROLES

    flag = owned(db, user, flag_id)
    if flag.status != OPEN:
        raise HTTPException(409, f"This flag is {flag.status}; only an Open flag takes the vet team's answer.")
    flag.answer = _words(text, "the vet team's answer")
    now = datetime.now(timezone.utc)
    flag.answered_by_user_id, flag.answered_at, flag.status = user.user_id, now, ANSWERED
    if user.role in ADMIN_ROLES:
        flag.action_taken, flag.not_an_issue = flag.answer, False
        flag.closed_by_user_id, flag.closed_at, flag.status = user.user_id, now, CLOSED
    db.flush()
    return flag


def close(db: Session, user: User, flag_id: int, action_taken: str, not_an_issue: bool) -> ReviewFlag:
    """Answered → Closed with the action taken; or Open/Answered → Closed as "not an issue", with the reason."""
    flag = owned(db, user, flag_id)
    if flag.status == CLOSED:
        raise HTTPException(409, "This flag is already closed.")
    if flag.status == OPEN and not not_an_issue:
        raise HTTPException(409, "Record the vet team's answer first, or close the flag as not an issue, saying why.")
    flag.action_taken = _words(action_taken, "why it is not an issue" if not_an_issue else "the action taken")
    flag.not_an_issue = bool(not_an_issue)
    flag.closed_by_user_id, flag.closed_at, flag.status = user.user_id, datetime.now(timezone.utc), CLOSED
    db.flush()
    return flag


# Plain words for the import's kinds of question.
KIND_TEXT = {
    "pc1_pregnant_pc2_open": "Pregnant at PC1, not pregnant at PC2",
    "client_report_differs": "The client's report differs from the register",
    "ambiguous_client": "Which client is meant is unclear",
    "recorded_differently": "Recorded differently in two places",
    "abort_date_not_in_register": "An abort in the treatment log, not in the register",
    "embryo_stage_two_values": "Two embryo stages recorded",
    # SRS FR2.48 (Phase 4b): the import's questions on other records.
    "possible_duplicate_sire": "This sire may be the same bull as another",
    "donor_code_not_one_to_one": "The register's donor code pairs with more than one tag",
    "client_report_unmatched": "A client report line matches no transfer",
    "treatment_cycle_unlinked": "A treatment cycle marked transferred links to no transfer, or to two",
    "lab_sheets_disagree": "Two lab sheets give different counts for one session",
    "breaks_entry_rule": "Imported as recorded, but breaks a rule a new record must meet",
    "order_line_unlinked": "An order line that cannot be linked to a transfer",
    "grader_disagreement": "The grader and the embryologist differ by two grades",
}
