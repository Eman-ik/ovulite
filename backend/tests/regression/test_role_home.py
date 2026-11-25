"""Regression: each role's home (SRS FR7.11, FRONTEND_SPEC §3; demo critical path step 12, DEC-107).

Every staff role had the same "Performance Overview" page with a generic picture and the same "Today" tiles, one of
which ("Transfers scheduled today") counted the transfers *recorded* today. Now ``GET /dashboard/home`` gives each
role its own few figures, computed on the server with the rules the other pages use.
"""
from datetime import date, datetime, timedelta, timezone

from app.models import ETTransfer, Recipient
from app.models.client import Client
from app.models.client_order import ClientOrder
from app.models.donor import Donor
from app.models.embryo import Embryo
from app.models.embryo_bank import StorageLocation
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.planned_transfer import PlannedTransfer
from app.models.pregnancy_check import PregnancyCheck
from app.models.protocol import Protocol
from app.models.review_flag import ReviewFlag
from app.models.synchronization_enrollment import SynchronizationEnrollment

from ..et_numbers import next_et_number
from .two_organizations import add_user, headers, login

TODAY = date.today()


def _ago(days: int) -> date:
    return TODAY - timedelta(days=days)


def _home(client, h, expected=200):
    response = client.get("/dashboard/home", headers=h)
    assert response.status_code == expected, response.text
    return response.json()


def _items(body) -> dict:
    return {i["key"]: i for i in body["items"]}


def _role_headers(client, db_session, org, role):
    add_user(db_session, org, f"home_{role}", role)
    return headers(login(client, f"home_{role}"))


def test_fr7_11_each_role_has_its_own_home_and_a_viewer_none(client, auth_headers, db_session, admin_org_id):
    org = admin_org_id
    expected = {
        "admin": ("The programme today", {"messages_waiting", "signups_waiting", "review_flags_open", "qc_alerts_open", "checks_overdue",
                                          "transfers_this_week", "plans_for_action", "orders_open"}),
        "embryologist": ("Today in the laboratory", {"opu_sessions_today", "batches_in_culture", "embryos_to_grade",
                                                     "embryos_transferable", "bank_places", "storage_ending",
                                                     "qc_alerts_open"}),
        "veterinarian": ("Today in the field", {"transfers_planned_today", "checks_overdue", "checks_due",
                                                "transfer_days", "recipients_in_sync", "inseminations_awaiting"}),
        "researcher": ("The programme's results", {"pregnancy_first_check", "awaiting_result", "lost_to_follow_up",
                                                   "blastocyst_rate"}),
    }
    for role, (title, keys) in expected.items():
        h = auth_headers if role == "admin" else _role_headers(client, db_session, org, role)
        body = _home(client, h)
        assert body["title"] == title, role
        assert set(_items(body)) == keys, role
        assert all(i["link"].startswith("/") for i in body["items"])
    # Viewers reach no staff endpoint: their home is the results page (FR7.31).
    _home(client, _role_headers(client, db_session, org, "viewer"), expected=403)


def test_fr7_11_the_administrators_home_counts_what_waits_for_them(client, auth_headers, db_session, admin_org_id):
    org = admin_org_id
    signed_up = client.post("/auth/register", json={"username": "home_prospect", "password": "HomeProspect2026!",
                                                    "email": "home_prospect@example.org", "full_name": "Prospect",
                                                    "signup_reason": "To see the programme's results"})
    assert signed_up.status_code in (200, 201), signed_up.text
    t = ETTransfer(organization_id=org, et_number=next_et_number(), et_date=_ago(70))  # first check overdue
    recent = ETTransfer(organization_id=org, et_number=next_et_number(), et_date=_ago(2))
    farm = Client(organization_id=org, name="Home Farm")
    db_session.add_all([t, recent, farm])
    db_session.flush()
    db_session.add_all([
        ReviewFlag(organization_id=org, record_type="transfer", transfer_id=t.transfer_id, kind="k", detail="d",
                   source_key="home-1"),
        ReviewFlag(organization_id=org, record_type="transfer", transfer_id=t.transfer_id, kind="k", detail="d",
                   source_key="home-2", status="Answered", answer="Kept", answered_at=datetime.now(timezone.utc)),
        ClientOrder(organization_id=org, client_id=farm.client_id, status="In progress", pregnancies_ordered=3),
        ClientOrder(organization_id=org, client_id=farm.client_id, status="New", pregnancies_ordered=1,
                    delivered_basis="First check"),
        ClientOrder(organization_id=org, client_id=farm.client_id, status="Completed", pregnancies_ordered=1),
    ])
    db_session.flush()
    items = _items(_home(client, auth_headers))
    assert items["signups_waiting"]["value"] == 1 and items["signups_waiting"]["tone"] == "attention"
    assert items["review_flags_open"]["value"] == 1
    assert items["review_flags_open"]["detail"].startswith("1 answered")
    assert items["checks_overdue"]["value"] == 1
    assert items["transfers_this_week"]["value"] == 1  # the 70-day-old transfer is not this week's
    assert items["orders_open"]["value"] == 2  # a completed order is not open
    assert items["orders_open"]["detail"].startswith("1 of them record no definition")
    assert "due date" in items["orders_open"]["detail"]  # none is called "behind schedule"


def test_fr7_11_the_laboratorys_home(client, db_session, admin_org_id):
    org = admin_org_id
    h = _role_headers(client, db_session, org, "embryologist")
    donor = Donor(organization_id=org, tag_id="HOME-DONOR")
    db_session.add(donor)
    db_session.flush()
    opu = OPUSession(organization_id=org, donor_id=donor.donor_id, opu_date=TODAY)
    db_session.add(opu)
    db_session.flush()
    place, spare = (StorageLocation(organization_id=org, tank="T", canister="C", cane="K", position=str(n))
                    for n in (1, 2))
    db_session.add_all([
        IVFBatch(organization_id=org, opu_id=opu.opu_id, ivf_date=_ago(2)),
        IVFBatch(organization_id=org, opu_id=opu.opu_id, ivf_date=_ago(5)),
        IVFBatch(organization_id=org, opu_id=opu.opu_id, ivf_date=_ago(5)),
        IVFBatch(organization_id=org, opu_id=opu.opu_id, ivf_date=_ago(6), blastocysts=3, cleaved_embryos=6),  # counted
        IVFBatch(organization_id=org, opu_id=opu.opu_id, ivf_date=_ago(30)),  # not in culture any more
        Embryo(organization_id=org, status="In Culture"),
        Embryo(organization_id=org, status="In Culture", grade=1),
        Embryo(organization_id=org, status="Transferable"),
        place, spare,
    ])
    db_session.flush()
    db_session.add_all([
        Embryo(organization_id=org, status="Frozen", fresh_or_frozen="Frozen", freezing_date=_ago(700),
               storage_location_id=place.location_id, storage_end_date=TODAY + timedelta(days=20)),
        Embryo(organization_id=org, status="Frozen", fresh_or_frozen="Frozen", freezing_date=_ago(800),
               storage_end_date=_ago(3)),  # no place recorded, storage ended
    ])
    db_session.flush()
    items = _items(_home(client, h))
    assert items["opu_sessions_today"]["value"] == 1
    assert items["batches_in_culture"]["value"] == 3
    assert items["batches_in_culture"]["detail"].startswith("Day 2: 1 · Day 5: 2")
    assert items["embryos_to_grade"]["value"] == 1
    assert items["embryos_transferable"]["value"] == 1
    assert items["bank_places"]["value"] == 1
    assert "1 of 2 places hold a frozen embryo; 1 frozen embryos have no place" in items["bank_places"]["detail"]
    assert items["storage_ending"]["value"] == 2
    assert items["storage_ending"]["detail"] == "1 already past their storage end"


def test_fr7_11_the_fields_home(client, db_session, admin_org_id):
    org = admin_org_id
    h = _role_headers(client, db_session, org, "veterinarian")
    cows = [Recipient(organization_id=org, tag_id=f"HOME-COW-{n}") for n in range(4)]
    embryos = [Embryo(organization_id=org, status="Assigned") for _ in range(3)]
    protocol = Protocol(organization_id=org, name="Home protocol")
    db_session.add_all([*cows, *embryos, protocol])
    db_session.flush()
    t = ETTransfer(organization_id=org, et_number=next_et_number(), et_date=_ago(40))
    db_session.add(t)
    db_session.flush()
    db_session.add_all([
        PlannedTransfer(organization_id=org, recipient_id=cows[0].recipient_id, embryo_id=embryos[0].embryo_id,
                        planned_date=TODAY),
        PlannedTransfer(organization_id=org, recipient_id=cows[1].recipient_id, embryo_id=embryos[1].embryo_id,
                        planned_date=_ago(5)),  # listed for action
        PlannedTransfer(organization_id=org, recipient_id=cows[2].recipient_id, embryo_id=embryos[2].embryo_id,
                        planned_date=TODAY + timedelta(days=3)),
        PregnancyCheck(organization_id=org, transfer_id=t.transfer_id, check_date=_ago(25), result="Recheck",
                       days_post_transfer=15),  # a recheck unresolved for 25 days: overdue
        SynchronizationEnrollment(organization_id=org, recipient_id=cows[3].recipient_id,
                                  protocol_id=protocol.protocol_id, start_date=_ago(3), status="Active"),
    ])
    db_session.flush()
    items = _items(_home(client, h))
    assert items["transfers_planned_today"]["value"] == 1
    assert items["transfers_planned_today"]["detail"].startswith("1 upcoming; 1 more than 2 days past")
    assert items["checks_overdue"]["value"] == 1
    assert "1 rechecks listed" in items["checks_overdue"]["detail"]
    assert items["recipients_in_sync"]["value"] == 1


def test_fr7_11_the_researchers_home_gives_counts_and_a_valid_interval_only(client, db_session, admin_org_id):
    org = admin_org_id
    h = _role_headers(client, db_session, org, "researcher")
    results = ["Pregnant"] * 3 + ["Open", "Open", "Recheck", None]
    db_session.add_all([ETTransfer(organization_id=org, et_number=next_et_number(), et_date=_ago(90), pc1_result=r)
                        for r in results])
    db_session.add(ETTransfer(organization_id=org, et_number=next_et_number(), et_date=_ago(90),
                              follow_up_lost_on=_ago(40), follow_up_lost_reason="Sold"))
    donor = Donor(organization_id=org, tag_id="HOME-R-DONOR")
    db_session.add(donor)
    db_session.flush()
    opu = OPUSession(organization_id=org, donor_id=donor.donor_id, opu_date=_ago(60))
    db_session.add(opu)
    db_session.flush()
    db_session.add_all([IVFBatch(organization_id=org, opu_id=opu.opu_id, ivf_date=_ago(60), cleaved_embryos=10,
                                 blastocysts=4),
                        IVFBatch(organization_id=org, opu_id=opu.opu_id, ivf_date=_ago(60), cleaved_embryos=8)])
    db_session.flush()
    items = _items(_home(client, h))
    rate = items["pregnancy_first_check"]
    assert (rate["numerator"], rate["denominator"]) == (3, 5)  # Recheck is not a result
    assert 0.2 < rate["ci_lower"] < 0.6 < rate["ci_upper"] < 0.95
    assert items["awaiting_result"]["value"] == 2  # Recheck and blank; lost to follow-up is neither
    assert items["lost_to_follow_up"]["value"] == 1
    blasts = items["blastocyst_rate"]
    assert (blasts["numerator"], blasts["denominator"]) == (4, 10)  # a batch without its blastocyst count is left out
    assert blasts["ci_lower"] is None and "not independent" in blasts["detail"]


def test_fr7_11_a_figure_that_cannot_be_computed_is_never_a_zero(client, auth_headers, monkeypatch):
    from app.services import qc_alerts  # the QC alert list lives there since Phase 5b (MAINT-1)

    def broken(db, organization_id):
        raise RuntimeError("QC failed")

    monkeypatch.setattr(qc_alerts, "current_alerts", broken)
    item = _items(_home(client, auth_headers))["qc_alerts_open"]
    assert item["value"] is None and "could not be computed" in item["detail"]
