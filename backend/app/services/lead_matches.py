"""A lead that may be someone already known (owner, 12 December 2026; DEC-183).

A visitor who writes twice, or a client who writes from the public page, should not become a second client unnoticed.
Each lead is compared with the other leads and with the clients by its phone (the last ten digits, so "+92 300 1234567"
and "03001234567" meet), its email (letter case aside) and its farm (by name, letter case and spaces aside, against the
clients' names and their farms). A match is said, never acted on: the administrator decides, and Make client asks to be
confirmed when the lead may be a client already.
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Optional

from sqlalchemy.orm import Session

from app.models.client import Client
from app.models.laboratory import Laboratory
from app.models.public_inquiry import PublicInquiry


def phone_key(phone: Optional[str]) -> Optional[str]:
    digits = re.sub(r"\D", "", phone or "")
    return digits[-10:] if len(digits) >= 7 else None


def email_key(email: Optional[str]) -> Optional[str]:
    value = (email or "").strip().lower()
    return value or None


def name_key(name: Optional[str]) -> Optional[str]:
    value = " ".join((name or "").lower().split())
    return value or None


def _keys(phone, email, farm) -> list[tuple[str, str]]:
    keys = [("phone", phone_key(phone)), ("email", email_key(email)), ("farm", name_key(farm))]
    return [(kind, key) for kind, key in keys if key]


def _client_index(db: Session, org: int) -> dict[tuple[str, str], set[int]]:
    index: dict[tuple[str, str], set[int]] = defaultdict(set)
    for c in db.query(Client).filter(Client.organization_id == org):
        for key in _keys(c.contact_phone, c.contact_email, c.name):
            index[key].add(c.client_id)
    for client_id, name in db.query(Laboratory.client_id, Laboratory.name).filter(
            Laboratory.organization_id == org, Laboratory.client_id.isnot(None)):
        key = name_key(name)
        if key:
            index[("farm", key)].add(client_id)
    return index


def matches(db: Session, org: int, leads: list[PublicInquiry]) -> dict[int, dict]:
    """For each lead: the clients and the other leads it may be, with what they share."""
    clients = _client_index(db, org)
    codes = dict(db.query(Client.client_id, Client.code).filter(Client.organization_id == org))
    others: dict[tuple[str, str], set[int]] = defaultdict(set)
    every = db.query(PublicInquiry).filter(PublicInquiry.organization_id == org).all()
    for lead in every:
        for key in _keys(lead.phone, lead.email, lead.farm):
            others[key].add(lead.inquiry_id)
    by_id = {lead.inquiry_id: lead for lead in every}
    out: dict[int, dict] = {}
    for lead in leads:
        found_clients: dict[int, list[str]] = defaultdict(list)
        found_leads: dict[int, list[str]] = defaultdict(list)
        for kind, key in _keys(lead.phone, lead.email, lead.farm):
            for client_id in clients.get((kind, key), ()):
                if client_id != lead.client_id and kind not in found_clients[client_id]:
                    found_clients[client_id].append(kind)
            for other in others.get((kind, key), ()):
                if other != lead.inquiry_id and kind not in found_leads[other]:
                    found_leads[other].append(kind)
        said = [f"Client {codes.get(c) or c} (same {', '.join(kinds)})" for c, kinds in sorted(found_clients.items())]
        said += [f"Message from {by_id[i].name}, {by_id[i].created_at:%d %b %Y} (same {', '.join(kinds)})"
                 for i, kinds in sorted(found_leads.items())]
        out[lead.inquiry_id] = {"same_as": said, "client_ids": sorted(found_clients)}
    return out
