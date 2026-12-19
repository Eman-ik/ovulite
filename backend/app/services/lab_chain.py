"""A laboratory record and the records below it stay consistent (SRS FR3.13; the Must gaps, step 20).

The chain is OPU session -> IVM batch -> IVF batch -> embryos (their observations, freezing and transfer). Two kinds
of rule keep it whole when a record is added or corrected.

**Refused** (422, naming the record that would break):
- counts: the oocytes put into maturation (IVM batches) or straight into fertilization (IVF batches without an IVM
  batch) cannot exceed the session's oocytes recovered; the oocytes an IVF batch uses cannot exceed its IVM batch's
  mature ones; an IVF batch cannot record fewer cleaved embryos than the embryos recorded from it, nor fewer
  blastocysts than its embryos at a blastocyst stage (IETS 5 to 9). The SRS's own example: lowering "recovered" below
  the number already put to maturation is refused.
- dates: an IVM batch cannot precede its OPU session, nor an IVF batch its OPU session or IVM batch; an IVF batch
  cannot be dated after the freezing, an observation or the transfer of one of its embryos.
A rule is checked only when the create or the edit gives one of the values it relates, so a record imported before
the rule stays editable in its other fields (REL-10).

**Followed**: what an embryo inherits from its batch (BR3.4, `embryo_lineage`) follows a correction of the session
or the batch: the OPU date, the donor (none for a pooled session), the sire, and the session itself. Each embryo's
change is kept as a correction of its own, with the reason given ("Follows OPU session #4: ...").
"""
from __future__ import annotations

from datetime import date
from typing import Iterable, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.embryo import Embryo
from app.models.embryo_observation import EmbryoObservation
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.ivm_batch import IVMBatch
from app.models.opu_session import OPUSession
from app.services.embryo_codes import label as embryo_label

BLASTOCYST_STAGES = range(5, 10)  # IETS 5 early blastocyst to 9 hatched blastocyst


def _refuse(message: str) -> None:
    raise HTTPException(422, f"{message} (SRS FR3.13).")


def _total(values: Iterable[Optional[int]]) -> int:
    return sum(v for v in values if v is not None)


def _as_of(values: dict, record, field: str):
    """The field as the record would stand: the new value when given, else what is recorded."""
    if field in values:
        return values[field]
    return getattr(record, field, None) if record is not None else None


def _ivm_batches(db: Session, opu_id: int, org: int) -> list[IVMBatch]:
    return db.query(IVMBatch).filter(IVMBatch.opu_id == opu_id, IVMBatch.organization_id == org).all()


def _ivf_batches(db: Session, org: int, **where) -> list[IVFBatch]:
    q = db.query(IVFBatch).filter(IVFBatch.organization_id == org)
    for field, value in where.items():
        q = q.filter(getattr(IVFBatch, field) == value)
    return q.all()


def _embryos_of(db: Session, org: int, **where) -> list[Embryo]:
    q = db.query(Embryo).filter(Embryo.organization_id == org)
    for field, value in where.items():
        q = q.filter(getattr(Embryo, field) == value)
    return q.all()


def _put_to_use(ivms: list[IVMBatch], ivfs: list[IVFBatch], *, skip_ivm=None, skip_ivf=None) -> int:
    """Oocytes of a session already put into maturation, or straight into fertilization."""
    return (_total(b.oocytes_in for b in ivms if b is not skip_ivm)
            + _total(b.oocytes_used for b in ivfs if b.ivm_batch_id is None and b is not skip_ivf))


# ── The OPU session ──────────────────────────────────────────────────────────────────────────────────────────────────

def check_opu(db: Session, session: OPUSession, values: dict) -> None:
    """An edit of a session against its IVM and IVF batches."""
    org = session.organization_id
    ivms, ivfs = _ivm_batches(db, session.opu_id, org), _ivf_batches(db, org, opu_id=session.opu_id)
    recovered = _as_of(values, session, "oocytes_recovered")
    if "oocytes_recovered" in values and recovered is not None:
        put = _put_to_use(ivms, ivfs)
        if put > recovered:
            _refuse(f"OPU session #{session.opu_id} cannot record {recovered} oocytes recovered: {put} of its oocytes "
                    "are already recorded in its IVM or IVF batches")
    opu_date = _as_of(values, session, "opu_date")
    if "opu_date" in values and opu_date is not None:
        earlier = ([f"IVM batch #{b.ivm_batch_id} ({b.ivm_date})" for b in ivms if b.ivm_date and b.ivm_date < opu_date]
                   + [f"IVF batch #{b.ivf_batch_id} ({b.ivf_date})" for b in ivfs if b.ivf_date and b.ivf_date < opu_date])
        if earlier:
            _refuse(f"OPU session #{session.opu_id} cannot be dated {opu_date}: {', '.join(earlier)} would come before it")


def follow_opu(db: Session, session: OPUSession, before: dict, reason: Optional[str], user) -> int:
    """Carry a corrected OPU date or set of donors to the session's embryos. Returns how many embryos changed."""
    date_changed = before.get("opu_date") != session.opu_date
    donors_changed = "donor_ids" in before and list(before["donor_ids"] or []) != list(session.donor_ids or [])
    if not (date_changed or donors_changed):
        return 0
    donor = None if session.pooled else (session.donor_ids[0] if session.donor_ids else session.donor_id)
    wanted = {}
    if date_changed:
        wanted["opu_date"] = session.opu_date
    if donors_changed:
        wanted["donor_id"] = donor
    return _carry(db, _embryos_of(db, session.organization_id, opu_id=session.opu_id), wanted,
                  f"Follows OPU session #{session.opu_id}: {(reason or '').strip()}", user)


# ── The IVM batch ────────────────────────────────────────────────────────────────────────────────────────────────────

def check_ivm(db: Session, session: OPUSession, batch: Optional[IVMBatch], values: dict) -> None:
    """A new IVM batch (batch None) or an edit, against its OPU session above and its IVF batches below."""
    org = session.organization_id
    oocytes_in = _as_of(values, batch, "oocytes_in")
    if "oocytes_in" in values and oocytes_in is not None and session.oocytes_recovered is not None:
        put = _put_to_use(_ivm_batches(db, session.opu_id, org), _ivf_batches(db, org, opu_id=session.opu_id),
                          skip_ivm=batch) + oocytes_in
        if put > session.oocytes_recovered:
            _refuse(f"OPU session #{session.opu_id} recovered {session.oocytes_recovered} oocytes; this IVM batch would "
                    f"bring those put to use to {put}")
    below = _ivf_batches(db, org, ivm_batch_id=batch.ivm_batch_id) if batch is not None else []
    mature = _as_of(values, batch, "mature_oocytes_out")
    if batch is not None and "mature_oocytes_out" in values and mature is not None:
        used = _total(b.oocytes_used for b in below)
        if used > mature:
            _refuse(f"IVM batch #{batch.ivm_batch_id} cannot record {mature} mature oocytes: its IVF batches already "
                    f"use {used}")
    ivm_date = _as_of(values, batch, "ivm_date")
    if "ivm_date" in values and ivm_date is not None:
        if session.opu_date and ivm_date < session.opu_date:
            _refuse(f"An IVM batch cannot be dated {ivm_date}, before its OPU session #{session.opu_id} "
                    f"({session.opu_date})")
        earlier = [f"IVF batch #{b.ivf_batch_id} ({b.ivf_date})" for b in below if b.ivf_date and b.ivf_date < ivm_date]
        if earlier:
            _refuse(f"IVM batch #{batch.ivm_batch_id} cannot be dated {ivm_date}: {', '.join(earlier)} would come "
                    "before it")


# ── The IVF batch ────────────────────────────────────────────────────────────────────────────────────────────────────

def check_ivf(db: Session, batch: Optional[IVFBatch], values: dict, org: int) -> None:
    """A new IVF batch (batch None) or an edit, against its OPU session and IVM batch above and its embryos below."""
    opu_id, ivm_id = _as_of(values, batch, "opu_id"), _as_of(values, batch, "ivm_batch_id")
    session = db.get(OPUSession, opu_id) if opu_id else None
    ivm = db.get(IVMBatch, ivm_id) if ivm_id else None
    if session is not None and session.organization_id != org:
        session = None  # another organization's record: the tenancy rule refuses it in its own words
    if ivm is not None and ivm.organization_id != org:
        ivm = None
    linked = {"opu_id", "ivm_batch_id"} & values.keys()

    used = _as_of(values, batch, "oocytes_used")
    if ("oocytes_used" in values or linked) and used is not None:
        if ivm is not None and ivm.mature_oocytes_out is not None:
            others = _total(b.oocytes_used for b in _ivf_batches(db, org, ivm_batch_id=ivm.ivm_batch_id)
                            if b is not batch)
            if others + used > ivm.mature_oocytes_out:
                _refuse(f"IVM batch #{ivm.ivm_batch_id} matured {ivm.mature_oocytes_out} oocytes; this IVF batch would "
                        f"bring those used to {others + used}")
        elif ivm is None and session is not None and session.oocytes_recovered is not None:
            put = _put_to_use(_ivm_batches(db, session.opu_id, org), _ivf_batches(db, org, opu_id=session.opu_id),
                              skip_ivf=batch) + used
            if put > session.oocytes_recovered:
                _refuse(f"OPU session #{session.opu_id} recovered {session.oocytes_recovered} oocytes; this IVF batch "
                        f"would bring those put to use to {put}")

    ivf_date = _as_of(values, batch, "ivf_date")
    if ("ivf_date" in values or linked) and ivf_date is not None:
        if session is not None and session.opu_date and ivf_date < session.opu_date:
            _refuse(f"An IVF batch cannot be dated {ivf_date}, before its OPU session #{session.opu_id} "
                    f"({session.opu_date})")
        if ivm is not None and ivm.ivm_date and ivf_date < ivm.ivm_date:
            _refuse(f"An IVF batch cannot be dated {ivf_date}, before its IVM batch #{ivm.ivm_batch_id} ({ivm.ivm_date})")

    if batch is None:
        return
    embryos = _embryos_of(db, org, ivf_batch_id=batch.ivf_batch_id)
    cleaved = _as_of(values, batch, "cleaved_embryos")
    if "cleaved_embryos" in values and cleaved is not None and len(embryos) > cleaved:
        _refuse(f"IVF batch #{batch.ivf_batch_id} cannot record {cleaved} cleaved embryos: {len(embryos)} embryos are "
                "recorded from it")
    blastocysts = _as_of(values, batch, "blastocysts")
    at_blastocyst = sum(1 for e in embryos if e.stage in BLASTOCYST_STAGES)
    if "blastocysts" in values and blastocysts is not None and at_blastocyst > blastocysts:
        _refuse(f"IVF batch #{batch.ivf_batch_id} cannot record {blastocysts} blastocysts: {at_blastocyst} of its "
                "embryos are recorded at a blastocyst stage")
    if "ivf_date" in values and ivf_date is not None and embryos:
        _check_embryo_dates(db, batch, embryos, ivf_date, org)


def _check_embryo_dates(db: Session, batch: IVFBatch, embryos: list[Embryo], ivf_date: date, org: int) -> None:
    ids = [e.embryo_id for e in embryos]
    named = {e.embryo_id: embryo_label(e) for e in embryos}
    earlier = [f"embryo {embryo_label(e)} frozen on {e.freezing_date}" for e in embryos
               if e.freezing_date and e.freezing_date < ivf_date]
    earlier += [f"embryo {named.get(o.embryo_id, f'#{o.embryo_id}')} observed on {o.observation_date}" for o in
                db.query(EmbryoObservation).filter(EmbryoObservation.embryo_id.in_(ids),
                                                   EmbryoObservation.organization_id == org)
                if o.observation_date and o.observation_date < ivf_date]
    earlier += [f"embryo {named.get(t.embryo_id, f'#{t.embryo_id}')} transferred on {t.et_date}" for t in
                db.query(ETTransfer).filter(ETTransfer.embryo_id.in_(ids), ETTransfer.organization_id == org)
                if t.et_date and t.et_date < ivf_date]
    if earlier:
        _refuse(f"IVF batch #{batch.ivf_batch_id} cannot be dated {ivf_date}: {'; '.join(earlier[:3])}"
                + (f" and {len(earlier) - 3} more" if len(earlier) > 3 else ""))


def follow_ivf(db: Session, batch: IVFBatch, before: dict, reason: Optional[str], user) -> int:
    """Carry a corrected sire or OPU session of the batch to its embryos. Returns how many embryos changed."""
    from app.services.embryo_lineage import lineage_of

    wanted = {}
    if before.get("sire_id") != batch.sire_id:
        wanted["sire_id"] = batch.sire_id
    if before.get("opu_id") != batch.opu_id:
        lineage = lineage_of(db, batch)
        wanted.update(opu_id=lineage["opu_id"], opu_date=lineage["opu_date"], donor_id=lineage["donor_id"])
    if not wanted:
        return 0
    return _carry(db, _embryos_of(db, batch.organization_id, ivf_batch_id=batch.ivf_batch_id), wanted,
                  f"Follows IVF batch #{batch.ivf_batch_id}: {(reason or '').strip()}", user)


# ── New embryos from a batch ─────────────────────────────────────────────────────────────────────────────────────────

def check_new_embryos(db: Session, batch: IVFBatch, stages: list[Optional[int]]) -> None:
    """Embryos about to be recorded from a batch against its cleaved and blastocyst counts."""
    existing = _embryos_of(db, batch.organization_id, ivf_batch_id=batch.ivf_batch_id)
    if batch.cleaved_embryos is not None and len(existing) + len(stages) > batch.cleaved_embryos:
        _refuse(f"IVF batch #{batch.ivf_batch_id} records {batch.cleaved_embryos} cleaved embryos and {len(existing)} "
                f"are recorded from it already: {len(stages)} more would be too many")
    at_blastocyst = (sum(1 for e in existing if e.stage in BLASTOCYST_STAGES)
                     + sum(1 for s in stages if s in BLASTOCYST_STAGES))
    if batch.blastocysts is not None and at_blastocyst > batch.blastocysts:
        _refuse(f"IVF batch #{batch.ivf_batch_id} records {batch.blastocysts} blastocysts: {at_blastocyst} embryos at "
                "a blastocyst stage would be too many")


# ── Carrying a correction down ───────────────────────────────────────────────────────────────────────────────────────

def _carry(db: Session, embryos: list[Embryo], wanted: dict, reason: str, user) -> int:
    from app.services.corrections import note_corrections

    changed = 0
    for embryo in embryos:
        changes = {field: value for field, value in wanted.items() if getattr(embryo, field) != value}
        if not changes:
            continue
        note_corrections(db, embryo, changes, reason, user)
        for field, value in changes.items():
            setattr(embryo, field, value)
        changed += 1
    return changed
