"""Finding cases (SRS FR2.7, FR2.8; Phase 4a).

FR2.7: one search term matches, in part and in any letter case, a transfer's ET number, its recipient's tag now or
earlier (`previous_tags`), its embryo's donor (a pooled session's donors too, and a donor's earlier tags), sire or
external identifier, its farm, its client (name, code or another name it was recorded under) or the register's
customer column. FR2.8: the filters (protocol, outcome, farm, client, data issue, a date range) combine.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import String, cast, func, or_, select

from app.models.client import Client
from app.models.donor import Donor
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.intake_governance import EmbryoIdentifier
from app.models.opu_session_donor import OPUSessionDonor
from app.models.previous_tag import PreviousTag
from app.models.recipient import Recipient
from app.models.sire import Sire


def matching(organization_id: int, term: str):
    """FR2.7: the condition a transfer meets when the term names it in any of the ways above."""
    like = f"%{term.strip()}%"
    earlier = lambda kind: select(PreviousTag.record_id).where(  # noqa: E731
        PreviousTag.organization_id == organization_id, PreviousTag.record_type == kind, PreviousTag.tag.ilike(like))
    recipients = select(Recipient.recipient_id).where(Recipient.organization_id == organization_id,
                                                      Recipient.tag_id.ilike(like))
    donors = select(Donor.donor_id).where(Donor.organization_id == organization_id, Donor.tag_id.ilike(like))
    donor_ids = donors.union(earlier("donor"))
    pooled = select(OPUSessionDonor.opu_id).where(OPUSessionDonor.donor_id.in_(donor_ids))
    sires = select(Sire.sire_id).where(Sire.organization_id == organization_id, Sire.name.ilike(like))
    identified = select(EmbryoIdentifier.embryo_id).where(EmbryoIdentifier.organization_id == organization_id,
                                                          EmbryoIdentifier.identifier.ilike(like))
    embryos = select(Embryo.embryo_id).where(Embryo.organization_id == organization_id, or_(
        Embryo.donor_id.in_(donor_ids), Embryo.opu_id.in_(pooled), Embryo.sire_id.in_(sires),
        Embryo.embryo_id.in_(identified)))
    clients = select(Client.client_id).where(Client.organization_id == organization_id, or_(
        Client.name.ilike(like), Client.code.ilike(like), Client.also_recorded_as.ilike(like)))
    return or_(
        cast(ETTransfer.et_number, String).ilike(like),
        ETTransfer.customer_id.ilike(like),
        ETTransfer.farm_location.ilike(like),
        ETTransfer.recipient_id.in_(recipients),
        ETTransfer.recipient_id.in_(earlier("recipient")),
        ETTransfer.embryo_id.in_(embryos),
        ETTransfer.client_id.in_(clients),
    )


def filtered(query, organization_id: int, *, search: Optional[str] = None, farm: Optional[str] = None,
             client_id: Optional[int] = None, date_from: Optional[date] = None, date_to: Optional[date] = None):
    """FR2.7 and FR2.8, added to a transfers query; each filter narrows the others."""
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=422, detail="The date range ends before it starts.")
    if search and search.strip():
        query = query.filter(matching(organization_id, search))
    if farm and farm.strip():
        query = query.filter(func.lower(func.trim(ETTransfer.farm_location)) == farm.strip().lower())
    if client_id is not None:
        query = query.filter(ETTransfer.client_id == client_id)
    if date_from is not None:
        query = query.filter(ETTransfer.et_date >= date_from)
    if date_to is not None:
        query = query.filter(ETTransfer.et_date <= date_to)
    return query
