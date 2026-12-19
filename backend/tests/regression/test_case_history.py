"""Regression: a case's history as a timeline (SRS FR2.5, BR2.5; demo critical path step 5, DEC-107).

The case timeline showed the OPU, IVF, freezing, transfer and the transfer's two summary results only, and read
losses and calvings from the import's JSON, so the embryo bank's moves and thaw, the checks as recorded (with their
method), an undated loss, lost to follow-up and the review flags' state were all missing. Now every recorded event
is there in order, an undated one last with no date invented, and the flags with their state.
"""
from datetime import date, datetime, timezone
from decimal import Decimal

from app.models import ETTransfer, ReviewFlag
from app.models.calving_record import CalvingRecord
from app.models.embryo import Embryo
from app.models.embryo_bank import EmbryoMove, EmbryoThaw, StorageLocation
from app.models.pregnancy_check import PregnancyCheck


def _timeline(client, h, transfer_id):
    response = client.get(f"/case-timeline/{transfer_id}/timeline", headers=h)
    assert response.status_code == 200, response.text
    return response.json()


def test_fr2_5_the_case_history_runs_from_the_embryo_bank_to_an_undated_loss(client, auth_headers, db_session,
                                                                             admin_org_id):
    org = {"organization_id": admin_org_id}
    embryo = Embryo(stage=7, grade=1, fresh_or_frozen="Frozen", status="Thawed", freezing_date=date(2025, 9, 1), **org)
    tank_a = StorageLocation(tank="A", canister="1", cane="3", position="2", **org)
    tank_b = StorageLocation(tank="B", canister="4", cane="1", position="5", **org)
    db_session.add_all([embryo, tank_a, tank_b])
    db_session.flush()
    transfer = ETTransfer(et_number=88501, et_date=date(2025, 10, 10), embryo_id=embryo.embryo_id,
                          cl_measure_mm=Decimal("18.00"), **org)  # as PostgreSQL's NUMERIC(5,2) returns it
    db_session.add(transfer)
    db_session.flush()
    db_session.add_all([
        EmbryoMove(embryo_id=embryo.embryo_id, to_location_id=tank_a.location_id, moved_on=date(2025, 9, 1), **org),
        EmbryoMove(embryo_id=embryo.embryo_id, from_location_id=tank_a.location_id, to_location_id=tank_b.location_id,
                   moved_on=date(2025, 9, 20), **org),
        EmbryoThaw(embryo_id=embryo.embryo_id, thawed_at=datetime(2025, 10, 10, 7, 0, tzinfo=timezone.utc),
                   survived=True, from_location_id=tank_b.location_id, transfer_id=transfer.transfer_id, **org),
        PregnancyCheck(transfer_id=transfer.transfer_id, check_date=date(2025, 11, 12), result="Pregnant",
                       method="Ultrasound", days_post_transfer=33, **org),
        PregnancyCheck(transfer_id=transfer.transfer_id, check_date=date(2025, 12, 20), result="Lost",
                       method="Rectal Palpation", days_post_transfer=71, **org),
        CalvingRecord(transfer_id=transfer.transfer_id, outcome="Abortion", calving_date=None, date_basis="not_recorded",
                      recorded_as="Abort 152 days", **org),
        ReviewFlag(record_type="transfer", transfer_id=transfer.transfer_id, kind="pc1_pregnant_pc2_open",
                   detail="Pregnant at PC1, not pregnant at PC2", source_key="h-1", **org),
        ReviewFlag(record_type="transfer", transfer_id=transfer.transfer_id, kind="ambiguous_client",
                   detail="Client unclear", source_key="h-2", status="Closed", action_taken="Kept as recorded",
                   closed_at=datetime.now(timezone.utc), not_an_issue=True, **org),
    ])
    db_session.flush()

    body = _timeline(client, auth_headers, transfer.transfer_id)
    events = body["events"]
    assert [e["kind"] for e in events] == ["freezing", "bank_move", "bank_move", "thaw", "transfer",
                                           "pregnancy_check", "pregnancy_check", "calving"]
    by = {e["kind"]: e for e in events}
    assert events[1]["label"] == "Placed in the embryo bank" and "Tank A" in events[1]["detail"]
    assert events[2]["label"] == "Moved in the embryo bank" and "From Tank A" in events[2]["detail"]
    assert "survived the thaw" in by["thaw"]["detail"] and "Tank B" in by["thaw"]["detail"]
    # The CL size without the column's padding zeros (DR-1): 18 mm, never "18.00 mm".
    assert (events[4]["label"], events[4]["detail"]) == ("Embryo transfer (ET 88501)", "Frozen embryo · CL 18 mm")
    assert (events[5]["label"], events[5]["detail"], events[5]["tone"]) == (
        "Pregnancy check: Pregnant", "Ultrasound · day 33 after the transfer", "positive")
    assert events[6]["label"].startswith("Pregnancy check: Lost") and events[6]["tone"] == "danger"
    # An undated loss is kept, last, with no date given to it (BR2.5, DR-31).
    assert (by["calving"]["date"], by["calving"]["label"]) == (None, "Pregnancy lost (abortion)")
    assert 'written "Abort 152 days"' in by["calving"]["detail"]
    flags = body["review_flags"]
    assert [(f["kind_text"], f["status"]) for f in flags] == [
        ("Pregnant at PC1, not pregnant at PC2", "Open"), ("Which client is meant is unclear", "Closed")]
    assert flags[1]["not_an_issue"] is True and flags[1]["action_taken"] == "Kept as recorded"


def test_fr2_5_an_older_record_shows_its_checks_and_lost_to_follow_up(client, auth_headers, db_session, admin_org_id):
    transfer = ETTransfer(organization_id=admin_org_id, et_number=88502, et_date=date(2025, 5, 1),
                          pc1_date=date(2025, 6, 2), pc1_result="Open", follow_up_lost_on=date(2025, 6, 20),
                          follow_up_lost_reason="Sold", follow_up_lost_note="Sold at market")
    db_session.add(transfer)
    db_session.flush()
    events = _timeline(client, auth_headers, transfer.transfer_id)["events"]
    assert [(e["kind"], e["label"]) for e in events] == [
        ("transfer", "Embryo transfer (ET 88502)"),
        ("pregnancy_check", "Pregnancy check 1: Open (not pregnant)"),
        ("lost_to_follow_up", "Lost to follow-up")]
    assert events[2]["detail"] == "Sold · Sold at market" and events[2]["tone"] == "warning"
