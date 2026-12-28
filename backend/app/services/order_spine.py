"""What a new order sets up (owner, 10 December 2026; migration 061, DEC-172, phase 2 of the order-driven flow).

* Breeds: the order's donor, sire and recipient breeds come from the breed list (``controlled_lists``). A breed the client
  brings and the list does not have is added from the order's form (``new_breeds``) and remembers that order
  (``added_for_order_id``); the list's own page adds none.
* Who supplies what: when the client supplies the donors, the semen or the recipients, the order names them (tags, or
  the sires' names). Each is found on the client's farm (a sire by its name) or registered there, with the order's
  breed; an animal that is deactivated, sold, dead or culled is refused.
* The client's farm: the one named, else the client's only farm. A farm the register does not have is made the client's;
  a farm of another client is refused.
* Lines: one per donor the client supplies (with the sire when the client supplies exactly one), else one per sire the
  client supplies, else one line. Each takes the order's purpose; a single line takes the pregnancies ordered. Lines made
  with the order leave it New: it is In progress once work is recorded against it.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.models.client_order import ClientOrder, ClientOrderLine
from app.models.controlled_list import ControlledListItem
from app.models.donor import Donor
from app.models.laboratory import Laboratory
from app.models.recipient import Recipient
from app.models.sire import Sire
from app.services import animal_status, controlled_lists, farms
from app.services.animal_tags import same_farm

BREED_FIELDS = ("donor_breed", "sire_breed", "recipient_breed")


def add_breeds(db: Session, organization_id: int, names: list[str],
               order: Optional[ClientOrder] = None) -> list[ControlledListItem]:
    """The breeds the client brings: added to the list (for this order, once it has its id), or brought back if
    retired. Returns the entries added."""
    added = []
    for name in names:
        item = (db.query(ControlledListItem)
                .filter(ControlledListItem.organization_id == organization_id, ControlledListItem.list_name == "breed",
                        func.lower(ControlledListItem.name) == name.strip().lower()).first())
        if item is None:
            item = ControlledListItem(organization_id=organization_id, list_name="breed", name=name.strip(),
                                      added_for_order_id=order.order_id if order is not None else None)
            db.add(item)
            added.append(item)
        elif not item.active:
            item.active = True
    db.flush()
    return added


def check_breeds(db: Session, organization_id: int, values: dict, record: object = None) -> dict:
    return controlled_lists.check_values(db, organization_id, "order", values, record)


def _breeds_of_work(db: Session, org: int, order: ClientOrder, field: str) -> list[tuple[str, str]]:
    """(what, its recorded breed) for every record of the order that has the breed ``field`` names: the recipients of
    its transfers, evaluations and open plans; the donors of its lines and OPU sessions; the sires of its lines, IVF
    batches and inseminations."""
    from app.models.embryo import Embryo
    from app.models.et_transfer import ETTransfer
    from app.models.insemination import InseminationCycle
    from app.models.ivf_batch import IVFBatch
    from app.models.opu_session import OPUSession
    from app.models.opu_session_donor import OPUSessionDonor
    from app.models.planned_transfer import PlannedTransfer
    from app.models.recipient_evaluation import RecipientEvaluation

    lines = [line_id for (line_id,) in db.query(ClientOrderLine.line_id).filter(
        ClientOrderLine.order_id == order.order_id, ClientOrderLine.organization_id == org)]
    if not lines:
        return []
    out: list[tuple[str, str]] = []
    if field == "recipient_breed":
        for what, query in (
            ("transfer", db.query(Recipient.tag_id, Recipient.breed).join(
                ETTransfer, ETTransfer.recipient_id == Recipient.recipient_id).filter(ETTransfer.order_line_id.in_(lines))),
            ("evaluation", db.query(Recipient.tag_id, Recipient.breed).join(
                RecipientEvaluation, RecipientEvaluation.recipient_id == Recipient.recipient_id)
                .filter(RecipientEvaluation.order_line_id.in_(lines))),
            ("planned transfer", db.query(Recipient.tag_id, Recipient.breed)
                .join(PlannedTransfer, PlannedTransfer.recipient_id == Recipient.recipient_id)
                .join(Embryo, Embryo.embryo_id == PlannedTransfer.embryo_id)
                .filter(Embryo.order_line_id.in_(lines), PlannedTransfer.status == "Planned")),
        ):
            out += [(f"recipient {tag} ({what})", breed) for tag, breed in query.filter(Recipient.organization_id == org)]
    elif field == "donor_breed":
        out += [(f"donor {tag} (order line)", breed) for tag, breed in db.query(Donor.tag_id, Donor.breed).join(
            ClientOrderLine, ClientOrderLine.donor_id == Donor.donor_id).filter(ClientOrderLine.line_id.in_(lines))]
        out += [(f"donor {tag} (OPU)", breed) for tag, breed in db.query(Donor.tag_id, Donor.breed)
                .join(OPUSessionDonor, OPUSessionDonor.donor_id == Donor.donor_id)
                .join(OPUSession, OPUSession.opu_id == OPUSessionDonor.opu_id)
                # DEC-206: a pooled donor collected for another order is that order's, not this one's.
                .filter(or_(and_(OPUSession.order_line_id.in_(lines), OPUSessionDonor.order_line_id.is_(None)),
                            OPUSessionDonor.order_line_id.in_(lines)), Donor.organization_id == org)]
    elif field == "sire_breed":
        for what, link, column in (("order line", ClientOrderLine, ClientOrderLine.line_id),
                                   ("IVF batch", IVFBatch, IVFBatch.order_line_id),
                                   ("insemination", InseminationCycle, InseminationCycle.order_line_id)):
            out += [(f"sire {name} ({what})", breed) for name, breed in db.query(Sire.name, Sire.breed)
                    .join(link, link.sire_id == Sire.sire_id).filter(column.in_(lines), Sire.organization_id == org)]
    return [(what, breed) for what, breed in out if breed and breed.strip()]


def check_breed_change(db: Session, org: int, order: ClientOrder, changes: dict) -> None:
    """The review's N4 (DEC-186): once work is linked to the order, a breed it asks for changes only if no record that
    agreed with the old breed would disagree with the new one. Correcting the order to the breed its records already
    have is allowed; an animal whose breed is not recorded is not counted."""
    for field, word in (("recipient_breed", "recipients"), ("donor_breed", "donors"), ("sire_breed", "sires")):
        if field not in changes:
            continue
        old, new = getattr(order, field), changes[field]
        norm = lambda b: (b or "").strip().lower()  # noqa: E731
        if norm(old) == norm(new) or not old:
            continue
        agreed = [what for what, breed in _breeds_of_work(db, org, order, field)
                  if norm(breed) == norm(old) and norm(breed) != norm(new)]
        if agreed:
            n = len(agreed)
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"{n} record{'s' if n != 1 else ''} of this order {'are' if n != 1 else 'is'} {old}: "
                                f"{', '.join(agreed[:3])}{' and more' if n > 3 else ''}. The order cannot ask for "
                                f"{new or 'no'} {word} while its work is {old}; correct those records first, or keep "
                                f"the order's breed.")


def client_farm(db: Session, organization_id: int, client_id: int, written: Optional[str]) -> Laboratory:
    """The farm the client's animals are kept at."""
    if written and written.strip():
        farm = farms.find(db, organization_id, written)
        if farm is None:
            farm = Laboratory(organization_id=organization_id, name=written.strip(), site_type="Farm", is_farm=True,
                              client_id=client_id, notes="Registered from a client order.")
            db.add(farm)
            db.flush()
            return farm
        if farm.client_id not in (None, client_id):
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"{farm.name} is another client's farm; name this client's own farm")
        if farm.client_id is None:
            farm.client_id = client_id
        if not farm.is_farm:
            farm.is_farm = True
        return farm
    own = (db.query(Laboratory).filter(Laboratory.organization_id == organization_id,
                                       Laboratory.client_id == client_id, Laboratory.is_farm.is_(True)).all())
    if len(own) == 1:
        return own[0]
    raise HTTPException(422, "Name the farm the client's animals are kept at: the client has "
                             + ("no farm registered" if not own else f"{len(own)} farms") + ".")


def _usable(animal) -> None:
    reason = animal_status.unavailable(animal, None)
    if reason:
        raise HTTPException(status.HTTP_409_CONFLICT, reason)


def _donor(db: Session, organization_id: int, tag: str, farm: Laboratory, breed: Optional[str]) -> Donor:
    found = (db.query(Donor).filter(Donor.organization_id == organization_id, Donor.tag_id == tag,
                                    same_farm(Donor.farm_location, farm.name)).first())
    if found is not None:
        _usable(found)
        return found
    donor = Donor(organization_id=organization_id, tag_id=tag, farm_location=farm.name, farm_id=farm.laboratory_id,
                  breed=breed, notes="Registered from a client order.")
    db.add(donor)
    return donor


def _recipient(db: Session, organization_id: int, tag: str, farm: Laboratory, breed: Optional[str]) -> Recipient:
    found = (db.query(Recipient).filter(Recipient.organization_id == organization_id, Recipient.tag_id == tag,
                                        same_farm(Recipient.farm_location, farm.name)).first())
    if found is not None:
        _usable(found)
        return found
    recipient = Recipient(organization_id=organization_id, tag_id=tag, farm_location=farm.name,
                          farm_id=farm.laboratory_id, breed=breed, notes="Registered from a client order.")
    db.add(recipient)
    return recipient


def _sire(db: Session, organization_id: int, name: str, breed: Optional[str]) -> Sire:
    found = (db.query(Sire).filter(Sire.organization_id == organization_id,
                                   func.lower(func.trim(Sire.name)) == name.lower()).first())
    if found is not None:
        if not found.active:
            raise HTTPException(status.HTTP_409_CONFLICT, f"Sire {found.name} is deactivated; nothing new is recorded "
                                "for it (SRS FR2.27).")
        return found
    sire = Sire(organization_id=organization_id, name=name, breed=breed, notes="Registered from a client order.")
    db.add(sire)
    return sire


def set_up(db: Session, order: ClientOrder, *, purpose: Optional[str], farm_written: Optional[str],
           donors: list[str], sires: list[str], recipients: list[str]) -> None:
    """The client's animals and the order's lines, for a new order (already added and flushed)."""
    org = order.organization_id
    farm = client_farm(db, org, order.client_id, farm_written) if (donors or recipients) else None
    donor_rows = [_donor(db, org, tag, farm, order.donor_breed) for tag in donors]
    sire_rows = [_sire(db, org, name, order.sire_breed) for name in sires]
    for tag in recipients:
        _recipient(db, org, tag, farm, order.recipient_breed)
    db.flush()

    if donor_rows:
        one_sire = sire_rows[0] if len(sire_rows) == 1 else None
        several = ", ".join(s.name for s in sire_rows) if len(sire_rows) > 1 else None
        lines = [dict(donor_id=d.donor_id, sire_id=one_sire.sire_id if one_sire else None,
                      notes=f"Sires the client brings: {several}" if several else None) for d in donor_rows]
    elif sire_rows:
        lines = [dict(donor_id=None, sire_id=s.sire_id, notes=None) for s in sire_rows]
    else:
        lines = [dict(donor_id=None, sire_id=None, notes=None)]
    quantity = order.pregnancies_ordered if len(lines) == 1 else None
    for number, line in enumerate(lines, start=1):
        db.add(ClientOrderLine(organization_id=org, order_id=order.order_id, line_number=number, purpose=purpose,
                               quantity=quantity, **line))
    db.flush()


# ── The laboratory's work for an order (migration 061) ──────────────────────────────────────────────────────────────

OPEN = ("New", "In progress")


def begun(order: ClientOrder) -> None:
    """New -> In progress when a line or a record linked to its lines starts the order (§3.12.9). Its start is kept
    (``started_at``, DEC-181) as Start order keeps it, with no planned day: the order was begun in this system, so its
    confirmed pregnancies are listed to hand over (``order_handoffs``); an order imported already In progress is not."""
    if order.status == "New":
        order.status = "In progress"
        if order.started_at is None:
            order.started_at = datetime.now(timezone.utc).replace(tzinfo=None)


def check_lab_link(db: Session, organization_id: int, line_id: Optional[int], what: str) -> None:
    """An OPU session or IVF batch may serve an order line (optional): one of an open order, for embryo transfer. The
    order is In progress from then on."""
    if line_id is None:
        return
    line = db.query(ClientOrderLine).filter(ClientOrderLine.line_id == line_id,
                                            ClientOrderLine.organization_id == organization_id).first()
    if line is None:
        raise HTTPException(422, "order_line_id does not identify an order line in your organization")
    order = line.order
    if order.status not in OPEN:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Order {order.code or order.order_id} is {order.status}: "
                            f"{what} is linked only to an order that is New or In progress")
    if line.purpose == "Insemination":
        raise HTTPException(422, f"Line {line.line_number} of order {order.code or order.order_id} is for insemination; "
                            f"{what} does not serve it")
    begun(order)


def check_insemination_line(db: Session, organization_id: int, line_id: Optional[int],
                            client_id: Optional[int]) -> Optional[int]:
    """An insemination recorded from its order's start (DEC-181) serves one of the order's lines: one of an open order,
    not for embryo transfer. It is the order's client's; a cycle written for another client is refused. Returns the
    client the cycle is for. The order is In progress from then on."""
    if line_id is None:
        return client_id
    line = db.query(ClientOrderLine).filter(ClientOrderLine.line_id == line_id,
                                            ClientOrderLine.organization_id == organization_id).first()
    if line is None:
        raise HTTPException(422, "order_line_id does not identify an order line in your organization")
    order = line.order
    name = order.code or f"Order {order.order_id}"
    if order.status not in OPEN:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Order {name} is {order.status}: an insemination is linked only "
                            "to an order that is New or In progress")
    if line.purpose == "Embryo transfer":
        raise HTTPException(422, f"Line {line.line_number} of order {name} is for embryo transfer; an insemination does "
                            "not serve it")
    if client_id is not None and client_id != order.client_id:
        raise HTTPException(422, f"The insemination is written for another client than order {name}'s")
    begun(order)
    return order.client_id


def line_of_session(db: Session, opu_id: Optional[int], organization_id: int) -> Optional[int]:
    """The order line an OPU session serves, which its IVF batch takes when it names none: only while its order is open.
    The work of an order cancelled or closed meanwhile goes on without it (DEC-206), never refused for it."""
    from app.models.opu_session import OPUSession

    if opu_id is None:
        return None
    return open_line(db, db.query(OPUSession.order_line_id).filter(
        OPUSession.opu_id == opu_id, OPUSession.organization_id == organization_id).scalar(), organization_id)


def open_line(db: Session, line_id: Optional[int], organization_id: int) -> Optional[int]:
    """The line, if its order is still New or In progress; else None (DEC-206)."""
    if line_id is None:
        return None
    status = (db.query(ClientOrder.status).join(ClientOrderLine, ClientOrderLine.order_id == ClientOrder.order_id)
              .filter(ClientOrderLine.line_id == line_id, ClientOrderLine.organization_id == organization_id).scalar())
    return line_id if status in OPEN else None


def order_label(record) -> str | None:
    """The order line a record serves, as the screens name it: "CO-2026-05, line 1"."""
    line = record.order_line
    if line is None:
        return None
    order = line.order
    return f"{order.code or f'Order {order.order_id}'}, line {line.line_number if line.line_number is not None else line.line_id}"
