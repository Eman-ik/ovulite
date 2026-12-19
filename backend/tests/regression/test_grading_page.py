"""The grading page (owner, 9 December): the embryo is chosen from a list and its details come from its record, and the
answer says which parts of the embryo move it."""
import pytest

from tests.regression.test_phase_7 import _grader_stub, _picture, _send

MEASUREMENTS = [  # the 36 of ml/grading/morphometrics.py, in the installed model's order
    "Radius ER", "Sum ER", "Mean grey ER", "Contrast RR", "Correlation RR", "Energy RR", "Homogeneity RR", "Deviation RR",
    "Mean grey RR", "Mode value RR", "Dark RR", "Bright RR", "Mean Count RR", "Contrast TE", "Correlation TE", "Energy TE",
    "Homogeneity TE", "Deviation TE", "Mean grey TE", "Mode grey TE", "Dark TE", "Bright TE", "Mean Count TE", "Area ICM",
    "Convex ICM", "Eccen ICM", "Mean ICM", "DC1", "Mean DC1", "LC1", "Mean LC1", "DC2", "Mean DC2", "LC2", "Mean LC2", "WSN"]


def _embryo(client, h, **fields):
    made = client.post("/embryos/", headers=h, json={"origin": "Brought in", **fields})
    assert made.status_code == 201, made.text
    return made.json()


def test_the_list_offers_only_embryos_the_grader_can_assess_with_their_records_details(client, auth_headers):
    h = auth_headers
    donor = client.post("/donors/", headers=h, json={"tag_id": "GRD-77", "breed": "Red Brahman"})
    assert donor.status_code == 201, donor.text
    ready = _embryo(client, h, donor_id=donor.json()["donor_id"], stage=7, grade=2, status="Transferable")
    early = _embryo(client, h, donor_id=donor.json()["donor_id"], stage=3, grade=1, status="In Culture")
    gone = _embryo(client, h, donor_id=donor.json()["donor_id"], stage=7, status="Discarded", discarded_reason="degenerated")
    listed = client.get("/grade/embryos", headers=h, params={"search": "GRD-77"})
    assert listed.status_code == 200, listed.text
    rows = {r["embryo_id"]: r for r in listed.json()}
    assert ready["embryo_id"] in rows and early["embryo_id"] not in rows and gone["embryo_id"] not in rows
    row = rows[ready["embryo_id"]]
    assert (row["stage"], row["grade"], row["donor_tag"], row["donor_breed"]) == (7, 2, "GRD-77", "Red Brahman")
    assert row["embryo_day"] is None  # no look and no IVF date: not guessed
    by_id = client.get("/grade/embryos", headers=h, params={"search": str(ready["embryo_id"])}).json()
    assert [r["embryo_id"] for r in by_id] == [ready["embryo_id"]]
    # An embryo is named by its code (DEC-188), so the list finds it by its code too; a degenerated one stays out.
    by_code = client.get("/grade/embryos", headers=h, params={"search": ready["code"]}).json()
    assert [r["embryo_id"] for r in by_code] == [ready["embryo_id"]]
    assert client.get("/grade/embryos", headers=h, params={"search": gone["code"]}).json() == []


def test_a_chosen_embryos_record_fills_the_details_kept_with_the_image(client, auth_headers, monkeypatch):
    h = auth_headers
    _grader_stub(monkeypatch)
    donor = client.post("/donors/", headers=h, json={"tag_id": "GRD-78", "breed": "Braford"}).json()
    embryo = _embryo(client, h, donor_id=donor["donor_id"], stage=6, grade=1, status="Transferable")
    kept = _send(client, h, _picture(), embryo_id=embryo["embryo_id"])
    assert kept["image_metadata"] == {"stage": 6, "manual_grade": 1, "donor_breed": "Braford"}
    assert kept["warnings"] == [] and kept["explanation"] == []


def test_every_measurement_belongs_to_one_part_of_the_embryo():
    from ml.grading.option_a import PARTS, part_of
    parts = {key for key, _ in PARTS}
    assert {part_of(name) for name in MEASUREMENTS} == parts
    with pytest.raises(ValueError):
        part_of("Something new")


def test_why_this_answer_is_the_change_when_a_part_is_set_to_the_average():
    pytest.importorskip("sklearn")
    import numpy as np
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC

    from ml.grading.option_a import explain
    rng = np.random.default_rng(7)
    x = rng.normal(size=(160, len(MEASUREMENTS)))
    icm = MEASUREMENTS.index("Area ICM")
    y = (x[:, icm] > 0).astype(int)  # 1 = poor, decided by the inner cell mass alone
    model = make_pipeline(StandardScaler(), SVC(probability=True, random_state=0)).fit(x, y)
    at_average = model.named_steps["standardscaler"].mean_.reshape(1, -1).copy()
    assert all(part["points"] == 0 for part in explain(model, MEASUREMENTS, at_average, 1))
    row = at_average.copy()
    row[0, icm] = -3.0  # far on the usable side; at the average the model leans poor
    parts = explain(model, MEASUREMENTS, row, 1)
    assert parts[0]["key"] == "inner_cell_mass" and parts[0]["toward"] == "usable" and parts[0]["points"] < -20
    assert all(p["toward"] == "neither" for p in parts[1:])
    assert sum(len(p["measurements"]) for p in parts) == len(MEASUREMENTS)
    assert {m["name"] for m in parts[0]["measurements"]} == {"Area ICM", "Convex ICM", "Eccen ICM", "Mean ICM", "WSN"}
