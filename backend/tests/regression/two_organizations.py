"""Helpers for regression tests that set two organizations' records against each other."""
from datetime import date

from app.auth.security import hash_password
from app.models import (
    Donor,
    Embryo,
    ETTransfer,
    IVFBatch,
    IVMBatch,
    Laboratory,
    OPUSession,
    Organization,
    Protocol,
    ProtocolLog,
    ProtocolStep,
    Recipient,
    Sire,
    SynchronizationEnrollment,
    Technician,
)
from app.models.user import User

PASSWORD = "Isolation!Test-2026"
DAY = date(2026, 3, 2)


def add_organization(db_session, slug):
    organization = Organization(name=f"Org {slug}", slug=slug)
    db_session.add(organization)
    db_session.flush()
    return organization


def add_user(db_session, organization_id, username, role):
    user = User(organization_id=organization_id, username=username, role=role,
                password_hash=hash_password(PASSWORD), full_name=username)
    db_session.add(user)
    db_session.flush()
    return user


def login(client, username, password=PASSWORD):
    # Asks for the refresh token in the body, as scripts do; the browser gets it only in a cookie (PLAN step 2.5).
    response = client.post("/auth/login", data={"username": username, "password": password},
                           headers={"X-Ovulite-Refresh-Token": "body"})
    assert response.status_code == 200, response.text
    return response.json()


def headers(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}


def seed_records(db_session, organization_id, tag):
    """One of each linked lab and ET record for one organization. Returns their ids by kind."""
    def add(row):
        db_session.add(row)
        db_session.flush()
        return row

    org = {"organization_id": organization_id}
    donor = add(Donor(tag_id=f"DONOR-{tag}", breed=f"Breed {tag}", **org))
    sire = add(Sire(name=f"SIRE {tag}", **org))
    recipient = add(Recipient(tag_id=f"REC-{tag}", **org))
    unenrolled = add(Recipient(tag_id=f"REC-{tag}-2", **org))
    technician = add(Technician(name=f"Tech {tag}", **org))
    protocol = add(Protocol(name=f"Protocol {tag}", **org))
    step = add(ProtocolStep(protocol_id=protocol.protocol_id, day_offset=0, step_name="CIDR in", is_transfer_day=False,
                            **org))
    laboratory = add(Laboratory(name=f"Lab {tag}", **org))
    opu = add(OPUSession(donor_id=donor.donor_id, opu_date=DAY, **org))
    ivm = add(IVMBatch(opu_id=opu.opu_id, **org))
    ivf = add(IVFBatch(opu_id=opu.opu_id, **org))
    embryo = add(Embryo(donor_id=donor.donor_id, sire_id=sire.sire_id, opu_id=opu.opu_id, ivf_batch_id=ivf.ivf_batch_id,
                        **org))
    transfer = add(ETTransfer(et_date=DAY, recipient_id=recipient.recipient_id, embryo_id=embryo.embryo_id, **org))
    # An embryo in no transfer: a new transfer may use it (SRS BR4.2 refuses one already in a transfer).
    free_embryo = add(Embryo(donor_id=donor.donor_id, sire_id=sire.sire_id, **org))
    enrollment = add(SynchronizationEnrollment(recipient_id=recipient.recipient_id, protocol_id=protocol.protocol_id,
                                               start_date=DAY, status="Active", **org))
    log = add(ProtocolLog(transfer_id=transfer.transfer_id, protocol_id=protocol.protocol_id, **org))
    return {
        "donor": donor.donor_id, "sire": sire.sire_id, "recipient": recipient.recipient_id,
        "technician": technician.technician_id, "protocol": protocol.protocol_id, "step": step.step_id,
        "laboratory": laboratory.laboratory_id, "opu": opu.opu_id, "ivm": ivm.ivm_batch_id, "ivf": ivf.ivf_batch_id,
        "embryo": embryo.embryo_id, "transfer": transfer.transfer_id, "enrollment": enrollment.enrollment_id,
        "log": log.log_id, "donor_tag": donor.tag_id, "unenrolled_recipient": unenrolled.recipient_id,
        "free_embryo": free_embryo.embryo_id,
    }
