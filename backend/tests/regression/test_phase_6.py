"""Phase 6: the laboratory's quality control and the pregnancy model's training from the database (DEC-136).

FR2.47: a voided record is left out of training. Training read only a fixed CSV, so a record voided in the app could
never leave it; `app/services/training_export.py` gives the rows from the database, through the data layer that leaves
voided records out, and the training code reads them as it reads the CSV.
"""
import csv
from datetime import date, timedelta

from tests.et_numbers import next_et_number


def _transfer(client, h, result):
    cow = client.post("/recipients/", headers=h, json={"tag_id": f"P6-{next_et_number()}"}).json()
    made = client.post("/transfers/", headers=h, json={
        "et_number": next_et_number(), "et_date": (date.today() - timedelta(days=60)).isoformat(),
        "recipient_id": cow["recipient_id"], "pc1_date": (date.today() - timedelta(days=30)).isoformat(),
        "pc1_result": result})
    assert made.status_code == 201, made.text
    return made.json()


def test_fr2_47_a_voided_transfer_is_left_out_of_training(client, auth_headers, db_session, admin_org_id, tmp_path):
    from app.services.training_export import COLUMNS, training_rows
    from ml.config import TARGET_COL
    from ml.features import build_feature_matrix
    h = auth_headers
    kept, voided = _transfer(client, h, "Pregnant"), _transfer(client, h, "Open")
    gone = client.delete(f"/transfers/{voided['transfer_id']}", headers=h, params={"reason": "entered twice"})
    assert gone.status_code in (200, 204), gone.text
    db_session.expire_all()
    rows = training_rows(db_session, admin_org_id)
    numbers = {r["et_number"] for r in rows}
    assert kept["et_number"] in numbers and voided["et_number"] not in numbers
    out = tmp_path / "training.csv"
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    frame = build_feature_matrix(str(out))  # read exactly as training reads its file
    assert str(voided["et_number"]) not in set(frame["et_number"].astype(str))
    assert set(frame[TARGET_COL]) <= {0, 1} and len(frame) == sum(1 for r in rows if r["pc1_result"] in ("Pregnant", "Open"))


def test_br8_1_quality_control_never_reads_a_date_day_first():
    from ml.qc.features import frame_from_records
    records = [{"et_date": "2025-05-01", "pc1_result": "Open"}, {"et_date": date(2025, 12, 3), "pc1_result": "Pregnant"}]
    frame = frame_from_records(records)
    assert list(frame["et_date"].dt.strftime("%Y-%m-%d")) == ["2025-05-01", "2025-12-03"]  # not 5 January, 12 March


def test_fr8_1_the_laboratory_is_judged_on_its_own_rates(client, auth_headers, db_session, admin_org_id):
    from app.models import IVFBatch, IVMBatch, OPUSession, Technician
    org = admin_org_id
    good, poor, rare = (Technician(organization_id=org, name=f"{n} {next_et_number()}") for n in ("Good", "Poor", "Rare"))
    db_session.add_all([good, poor, rare])
    session = OPUSession(organization_id=org, opu_date=date(2026, 3, 2), oocytes_recovered=20)  # no follicle count
    db_session.add(session)
    db_session.flush()
    ivm = IVMBatch(organization_id=org, opu_id=session.opu_id, ivm_date=date(2026, 3, 2))
    db_session.add(ivm)
    db_session.flush()
    for who, cleaved, count in ((good, 18, 12), (poor, 6, 12), (rare, 10, 3)):
        db_session.add_all([IVFBatch(organization_id=org, opu_id=session.opu_id, ivm_batch_id=ivm.ivm_batch_id,
                                     ivf_date=date(2026, 3, 3), oocytes_used=20, cleaved_embryos=cleaved, blastocysts=4,
                                     embryologist_id=who.technician_id, culture_media=None) for _ in range(count)])
    db_session.commit()
    body = client.get("/qc/lab", headers=auth_headers)
    assert body.status_code == 200, body.text
    measures = {m["measure"]: m for m in body.json()["measures"]}
    cleavage = measures["cleavage"]
    verdicts = {g["name"]: g["verdict"] for g in cleavage["groups"]["operator"]["groups"]}
    # A person is "worth reviewing", never higher or lower (SRS FR7.27; Phase 7f): both lie off the laboratory's rate.
    assert verdicts[good.name] == "worth reviewing" and verdicts[poor.name] == "worth reviewing"
    assert verdicts[rare.name] == "too few cases"  # 3 batches: listed, never judged (FR8.13)
    assert {g["name"]: g["verdict"] for g in cleavage["groups"]["medium"]["groups"]}["not recorded"] == "not recorded"
    assert cleavage["rate"] is not None and cleavage["interval"][0] < cleavage["rate"] < cleavage["interval"][1]
    recovery = measures["opu_recovery"]
    assert recovery["rate"] is None and "cannot be computed" in recovery["note"]  # never shown as 0
