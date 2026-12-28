"""Regression: an embryo is frozen only while it is fresh, for an order still running that stores embryos, and an order
is completed only when none of its embryos is left in the laboratory (owner, 13 December 2026; DEC-192).

1. **Fresh.** An embryo is frozen by day ``FREEZE_WITHIN_DAYS`` after its IVF (else after the day its record was made),
   and its freezing is recorded within ``FREEZE_RECORDED_WITHIN_DAYS`` of its day: an old record is never frozen now.
   An embryo of no order is frozen when fresh.
2. **The order.** An order's embryo is frozen only while the order is In progress and gives the months the client asked
   to store (not 0, not unrecorded).
3. **Completing.** An order with an embryo still in the laboratory (fresh or thawed) is not completed, by hand or by
   its last handover; the laboratory is asked to freeze or discard it, then an administrator to complete the order.
"""
from datetime import date, timedelta

from app.models.client_order import ClientOrder
from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer
from app.models.ivf_batch import IVFBatch
from app.models.opu_session import OPUSession
from app.models.order_delivery import OrderDelivery
from app.services.embryo_bank import FREEZE_RECORDED_WITHIN_DAYS, FREEZE_WITHIN_DAYS

from .test_dec_180 import _freeze, _fresh, _steps
from .test_order_progress import _client, _line, _order

TODAY = date.today()


def _ivf_embryo(db_session, org, ivf_days_ago, **fields):
    opu = OPUSession(organization_id=org, opu_date=TODAY - timedelta(days=ivf_days_ago + 1), oocytes_recovered=6)
    db_session.add(opu)
    db_session.flush()
    batch = IVFBatch(organization_id=org, opu_id=opu.opu_id, ivf_date=TODAY - timedelta(days=ivf_days_ago),
                     oocytes_used=4)
    db_session.add(batch)
    db_session.flush()
    embryo = Embryo(organization_id=org, origin="IVF", ivf_batch_id=batch.ivf_batch_id, opu_id=opu.opu_id,
                    status="Transferable", fresh_or_frozen="Fresh", **fields)
    db_session.add(embryo)
    db_session.flush()
    return embryo


def _running_order(client, h, db_session, org, status="In progress", **fields):
    farm = _client(db_session, org)
    order = _order(client, h, farm.client_id, **fields)
    line = _line(client, h, order["order_id"])["lines"][0]["line_id"]
    record = db_session.get(ClientOrder, order["order_id"])
    record.status = status
    record.close_reason = "Fewer delivered, accepted" if status == "Closed" else None
    record.cancel_reason = "The client stopped" if status == "Cancelled" else None
    db_session.flush()
    return order["order_id"], line


def test_an_embryo_is_frozen_while_it_is_fresh(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    # Made a few days ago, no order: frozen.
    young = _ivf_embryo(db_session, admin_org_id, 6)
    assert _freeze(client, h, young.embryo_id)["status"] == "Frozen"
    # Made long ago (an old record): never frozen now, whatever day is given.
    old = _ivf_embryo(db_session, admin_org_id, FREEZE_WITHIN_DAYS + 5)
    assert "frozen while fresh" in _freeze(client, h, old.embryo_id, 422)["detail"]
    late = (TODAY - timedelta(days=FREEZE_RECORDED_WITHIN_DAYS + 1)).isoformat()
    assert "recorded within" in _freeze(client, h, old.embryo_id, 422, freezing_date=late)["detail"]
    # A freezing typed in more than a week after its day is refused even for an embryo then fresh.
    then_fresh = _ivf_embryo(db_session, admin_org_id, FREEZE_RECORDED_WITHIN_DAYS + 3)
    day = (TODAY - timedelta(days=FREEZE_RECORDED_WITHIN_DAYS + 1)).isoformat()
    assert "recorded within" in _freeze(client, h, then_fresh.embryo_id, 422, freezing_date=day)["detail"]
    # An embryo with no batch is as old as its record: one made today is fresh.
    assert _freeze(client, h, _fresh(db_session, admin_org_id).embryo_id)["status"] == "Frozen"


def test_an_order_embryo_is_frozen_only_while_the_order_runs_and_stores(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    for status in ("Completed", "Closed", "Cancelled"):
        _, line = _running_order(client, h, db_session, admin_org_id, status=status, storage_months=12)
        refused = _freeze(client, h, _ivf_embryo(db_session, admin_org_id, 6, order_line_id=line).embryo_id, 409)
        assert f"is {status}: its embryos are no longer frozen" in refused["detail"]
    order_id, unrecorded = _running_order(client, h, db_session, admin_org_id)
    db_session.get(ClientOrder, order_id).storage_months = None  # an order imported without it
    db_session.flush()
    assert "set its storage" in _freeze(client, h, _ivf_embryo(db_session, admin_org_id, 6, order_line_id=unrecorded)
                                        .embryo_id, 409)["detail"]
    _, none = _running_order(client, h, db_session, admin_org_id, storage_months=0)
    assert "no storage (0 months)" in _freeze(client, h, _ivf_embryo(db_session, admin_org_id, 6, order_line_id=none)
                                              .embryo_id, 409)["detail"]
    _, stores = _running_order(client, h, db_session, admin_org_id, storage_months=6)
    assert _freeze(client, h, _ivf_embryo(db_session, admin_org_id, 6, order_line_id=stores).embryo_id)["status"] == "Frozen"


def test_an_order_is_completed_only_with_no_embryo_in_the_laboratory(client, auth_headers, db_session, admin_org_id):
    h = auth_headers
    order_id, line = _running_order(client, h, db_session, admin_org_id, storage_months=6,
                                    delivered_basis="Second check")
    order = db_session.get(ClientOrder, order_id)
    order.started_at = order.created_at
    left = _ivf_embryo(db_session, admin_org_id, 6, order_line_id=line)
    # DEC-206: an order is completed once its confirmed pregnancies reach the number ordered; a handover is of one.
    transfer = ETTransfer(organization_id=admin_org_id, et_date=TODAY - timedelta(days=70), order_line_id=line,
                          pc1_date=TODAY - timedelta(days=40), pc1_result="Pregnant",
                          pc2_date=TODAY - timedelta(days=5), pc2_result="Pregnant")
    db_session.add(transfer)
    db_session.flush()

    # By hand: refused, naming the embryo.
    version = client.get(f"/orders/{order_id}", headers=h).json()["version"]
    refused = client.put(f"/orders/{order_id}?version={version}", headers=h, json={"status": "Completed"})
    assert refused.status_code == 409 and "still in the laboratory" in refused.json()["detail"], refused.text
    assert left.code in refused.json()["detail"]

    # What was ordered is handed over: the laboratory is asked to freeze or discard the embryo; no "complete" yet.
    db_session.add(OrderDelivery(organization_id=admin_org_id, order_id=order_id, transfer_id=transfer.transfer_id,
                                 delivered_on=TODAY))
    db_session.flush()
    remaining = _steps(client, h, order_id, "remaining")
    assert len(remaining) == 1 and remaining[0]["team"] == "Laboratory" and left.code in remaining[0]["detail"]
    assert remaining[0]["link"] == f"/embryos/{left.embryo_id}" and not _steps(client, h, order_id, "complete")

    # Frozen (the client asked for 6 months): the administrators are asked to complete the order.
    _freeze(client, h, left.embryo_id)
    assert not _steps(client, h, order_id, "remaining")
    done = _steps(client, h, order_id, "complete")
    assert len(done) == 1 and done[0]["team"] == "Administrators" and done[0]["link"] == f"/orders/{order_id}"
