"""Regression: CL size to 0.01 mm (SRS DR-1; schema proposal change 3, migration 020, PLAN step 3.2, DEC-94).

`et_transfers.cl_measure_mm` was NUMERIC(5,1), so PostgreSQL stored a recorded 10.25 mm as 10.3 without an error, and
the models declared no precision at all, so a schema built from them (as these tests build theirs) could not show it.
The PostgreSQL side is checked live in `tests/e2e/test_transfers.py`; SQLite here keeps the declared scale.
"""
from decimal import Decimal

import pytest
from pydantic import ValidationError
from sqlalchemy import Numeric

import app.models  # noqa: F401  (registers every table)
from app.database import Base
from app.services.canonical_intake import CanonicalET
from tests.et_numbers import next_et_number

from .test_integrity_and_errors import _export

# What the migrations give each NUMERIC column (001_initial_schema, later tables, 020 for the CL).
MIGRATED = {
    ("et_transfers", "cl_measure_mm"): (5, 2),
    ("et_transfers", "bc_score"): (4, 2),
    ("recipient_evaluations", "body_condition_score"): (4, 2),
    ("donors", "birth_weight_epd"): (6, 2),
    ("sires", "birth_weight_epd"): (6, 2),
    ("predictions", "probability"): (5, 4),
    ("predictions", "confidence_lower"): (5, 4),
    ("predictions", "confidence_upper"): (5, 4),
    ("embryos", "ai_viability"): (5, 4),
    ("anomalies", "metric_value"): (8, 4),
    ("anomalies", "baseline_value"): (8, 4),
}


def _numeric_columns():
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            if isinstance(column.type, Numeric):
                yield table.name, column


def test_every_numeric_column_declares_the_precision_its_migration_gives():
    """A model without precision builds a schema that rounds nothing, so tests passed while PostgreSQL rounded."""
    undeclared = [f"{table}.{column.name}" for table, column in _numeric_columns()
                  if column.type.precision is None or column.type.scale is None]
    assert undeclared == []
    declared = {(table, column.name): (column.type.precision, column.type.scale) for table, column in _numeric_columns()}
    assert {key: declared.get(key) for key in MIGRATED} == MIGRATED


def _transfer(client, headers, **fields):
    """A new transfer to a fresh recipient: one awaiting a check cannot take another (DEC-87)."""
    recipient = client.post("/recipients/", headers=headers, json={"tag_id": f"CL-{next_et_number()}"})
    assert recipient.status_code == 201, recipient.text
    return client.post("/transfers/", headers=headers, json={
        "et_date": "2026-03-01", "et_number": next_et_number(), "recipient_id": recipient.json()["recipient_id"], **fields})


def test_dr_1_a_cl_size_keeps_its_hundredths(client, auth_headers):
    created = _transfer(client, auth_headers, cl_measure_mm=10.25)
    assert created.status_code == 201, created.text
    assert created.json()["cl_measure_mm"] == "10.25"
    transfer_id = created.json()["transfer_id"]
    assert client.get(f"/transfers/{transfer_id}", headers=auth_headers).json()["cl_measure_mm"] == "10.25"
    changed = client.put(f"/transfers/{transfer_id}", headers=auth_headers, json={"cl_measure_mm": "8.15"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["cl_measure_mm"] == "8.15"


def test_a_cl_size_is_sent_without_the_zeros_the_column_adds(client, auth_headers):
    """The column holds 18 as 18.00; sending that would claim a precision nobody measured."""
    for sent, shown in ((18, "18"), (18.5, "18.5"), ("12.30", "12.3")):
        created = _transfer(client, auth_headers, cl_measure_mm=sent)
        assert created.status_code == 201, created.text
        assert created.json()["cl_measure_mm"] == shown


@pytest.mark.parametrize("value", ["10.255", 10.255, "0.001"])
def test_a_third_decimal_is_refused_not_rounded(client, auth_headers, value):
    refused = _transfer(client, auth_headers, cl_measure_mm=value)
    assert refused.status_code == 422, refused.text
    assert "0.01 mm" in refused.text


def test_an_update_cannot_add_a_third_decimal(client, auth_headers):
    created = _transfer(client, auth_headers, cl_measure_mm=10.25)
    assert created.status_code == 201, created.text
    refused = client.put(f"/transfers/{created.json()['transfer_id']}", headers=auth_headers, json={"cl_measure_mm": "10.255"})
    assert refused.status_code == 422, refused.text
    assert client.get(f"/transfers/{created.json()['transfer_id']}", headers=auth_headers).json()["cl_measure_mm"] == "10.25"


def test_the_csv_intake_refuses_a_third_decimal():
    row = {"et_number": 1, "et_date": "2026-03-01", "recipient_tag": "R-1", "farm_location": "Farm", "embryo_stage": 7,
           "embryo_grade": 1}
    assert CanonicalET(**row, cl_measure_mm=10.25).cl_measure_mm == 10.25
    with pytest.raises(ValidationError, match="0.01 mm"):
        CanonicalET(**row, cl_measure_mm=10.255)


def test_the_export_writes_the_cl_as_recorded(client, auth_headers):
    for value in (10.25, 18):
        assert _transfer(client, auth_headers, cl_measure_mm=value).status_code == 201
    _, rows = _export(client, auth_headers, "transfers")
    assert sorted(row["cl_measure_mm"] for row in rows) == ["10.25", "18"]


def test_declared_scale_is_what_the_database_returns(db_session, client, auth_headers):
    """SQLite has no NUMERIC limit of its own: the declared scale is what keeps tests honest about stored values."""
    from app.models import ETTransfer

    created = _transfer(client, auth_headers, cl_measure_mm=10.25)
    db_session.expire_all()
    stored = db_session.get(ETTransfer, created.json()["transfer_id"]).cl_measure_mm
    assert stored == Decimal("10.25")
