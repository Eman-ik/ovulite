"""Regression: PLAN step 2.6, integrity and error answers (SRS SEC-14, FR10.11, FR10.7, SEC-18).

Before this step an unknown field was dropped with 200 (QA 1 November: `bogus_field` on a donor), and an update was
applied with none of the rules a new record meets; exported text could run as a spreadsheet formula and the file did
not say what it held; an uncaught ValueError's text was the answer, fixed messages had no request id, a 422 repeated
the values sent, and a generic 500 reached the browser without CORS headers, which it reports as "unreachable".
"""
import csv
import inspect
import typing
from datetime import date

import pytest
from pydantic import BaseModel

from app.main import app
from app.models import Donor, Embryo, OPUSession

from .two_organizations import add_user, headers, login

ORIGIN = {"Origin": "http://localhost:5174"}


@pytest.fixture
def lab(client, db_session, admin_org_id):
    add_user(db_session, admin_org_id, "integrity_lab", "embryologist")
    return headers(login(client, "integrity_lab"))


@pytest.fixture
def donor(db_session, admin_org_id):
    row = Donor(organization_id=admin_org_id, tag_id="INTEGRITY-D1", breed="Brahman")
    db_session.add(row)
    db_session.flush()
    return row


def _flat(items):
    for route in items:
        if hasattr(route, "effective_candidates"):
            yield from _flat(route.effective_candidates())
        elif hasattr(route, "dependant"):
            yield route


def _body_models():
    found = {}
    for route in _flat(app.routes):
        stack = [route.dependant]
        while stack:
            node = stack.pop()
            stack.extend(node.dependencies)
            for param in node.body_params:
                annotation = param.field_info.annotation
                for candidate in [annotation, *typing.get_args(annotation)]:
                    if inspect.isclass(candidate) and issubclass(candidate, BaseModel):
                        found[candidate] = f"{'/'.join(sorted(route.methods))} {route.path}"
    return found


# ── SEC-14: unknown fields, and updates checked like creations ────────────────────────────────────────────────────

def test_every_request_body_refuses_unknown_fields():
    """A new endpoint fails here until its request model refuses fields it does not have."""
    lax = {f"{model.__name__} ({where})" for model, where in _body_models().items()
           if model.model_config.get("extra") != "forbid"}
    assert len(_body_models()) >= 57
    assert lax == set()


def test_an_unknown_field_is_refused_and_nothing_is_saved(client, lab, donor, db_session):
    refused = client.put(f"/donors/{donor.donor_id}", headers=lab, json={"breed": "Nelore", "bogus_field": 1})
    assert refused.status_code == 422
    assert [(e["loc"], e["type"]) for e in refused.json()["detail"]] == [(["body", "bogus_field"], "extra_forbidden")]
    db_session.refresh(donor)
    assert donor.breed == "Brahman"


def test_an_update_cannot_remove_what_a_new_record_must_have(client, lab, donor):
    refused = client.put(f"/donors/{donor.donor_id}", headers=lab, json={"tag_id": None})
    assert refused.status_code == 422
    assert refused.json()["detail"][0]["loc"] == ["body", "tag_id"]


def test_an_update_cannot_break_a_rule_across_fields(client, lab, donor, db_session, admin_org_id, auth_headers):
    session = OPUSession(organization_id=admin_org_id, donor_id=donor.donor_id, opu_date=date(2026, 3, 2),
                         total_follicles=10, oocytes_recovered=8)
    db_session.add(session)
    db_session.flush()
    refused = client.put(f"/opu-sessions/{session.opu_id}", headers=auth_headers, json={"oocytes_recovered": 50})  # DEC-178
    assert refused.status_code == 422
    assert "cannot exceed total_follicles" in refused.json()["detail"][0]["msg"]
    assert client.put(f"/opu-sessions/{session.opu_id}", headers=auth_headers, json={"oocytes_recovered": 9}).status_code == 200


def test_an_embryo_update_gets_a_clear_answer_not_a_server_error(client, lab, db_session, admin_org_id, donor):
    """EmbryoUpdate had none of EmbryoCreate's rules, so a bad stage reached the database's own check and came back as
    a server error; now it is refused like a bad new embryo, saying why."""
    embryo = Embryo(organization_id=admin_org_id, donor_id=donor.donor_id, stage=7, grade=1, status="Transferable")
    db_session.add(embryo)
    db_session.flush()
    for change, why in (({"stage": 99}, "stage must be between 1 and 9"), ({"grade": 0}, "grade must be between 1 and 4"),
                        ({"status": "Whatever"}, "Status must be one of"), ({"fresh_or_frozen": "Thawed"}, "")):
        refused = client.put(f"/embryos/{embryo.embryo_id}", headers=lab, json=change)
        assert refused.status_code == 422, (change, refused.text)
        assert why in refused.json()["detail"][0]["msg"]


def test_an_older_record_that_breaks_a_rule_stays_editable(client, lab, db_session, admin_org_id, donor, auth_headers):
    """A rule the record already broke is not blamed on an edit that leaves it alone."""
    session = OPUSession(organization_id=admin_org_id, donor_id=donor.donor_id, opu_date=date(2025, 5, 1),
                         total_follicles=10, oocytes_recovered=12)  # imported before the rule
    db_session.add(session)
    db_session.flush()
    assert client.put(f"/opu-sessions/{session.opu_id}", headers=auth_headers, json={"notes": "checked"}).status_code == 200  # DEC-178
    assert client.put(f"/opu-sessions/{session.opu_id}", headers=auth_headers, json={"total_follicles": 12}).status_code == 200


def test_a_value_an_update_sets_must_pass_its_rule_even_on_an_older_record():
    """The helper itself: a field the update sets is judged on its own, not excused by the record's old problem."""
    from fastapi.exceptions import RequestValidationError
    from pydantic import ConfigDict, Field

    from app.services.update_rules import checked_changes

    class Create(BaseModel):
        name: str
        count: int = Field(ge=0)

    class Update(BaseModel):
        model_config = ConfigDict(extra="forbid")
        name: str | None = None
        count: int | None = None

    class Stored:  # an older record: a count the rule written later forbids
        name, count = "old", -5

    assert checked_changes(Stored(), Update(name="renamed"), Create) == {"name": "renamed"}
    with pytest.raises(RequestValidationError):
        checked_changes(Stored(), Update(count=-6), Create)
    assert checked_changes(Stored(), Update(count=3), Create) == {"count": 3}


def test_answers_carry_no_creation_rules():
    """A stored row that breaks a rule written later must still be readable: rules belong on what is written, not on
    what is read back. Embryo rules are kept because the database enforces the same ones (its CHECK constraints)."""
    with_rules = set()
    for route in _flat(app.routes):
        model = getattr(route, "response_model", None)
        for candidate in [model, *typing.get_args(model)]:
            if inspect.isclass(candidate) and issubclass(candidate, BaseModel):
                rules = candidate.__pydantic_decorators__
                if rules.field_validators or rules.model_validators:
                    with_rules.add(candidate.__name__)
    assert with_rules <= {"EmbryoResponse"}


# ── FR10.11, FR10.7: exports ──────────────────────────────────────────────────────────────────────────────────────

def _export(client, auth, dataset, **params):
    response = client.get(f"/reports/export/{dataset}", headers=auth, params=params)
    assert response.status_code == 200, response.text
    lines = response.text.splitlines()
    description = [line[2:] for line in lines if line.startswith("# ")]
    rows = list(csv.DictReader(line for line in lines if not line.startswith("#")))
    return description, rows


def test_exported_text_cannot_run_as_a_formula(client, lab, db_session, admin_org_id):
    risky = Donor(organization_id=admin_org_id, tag_id='=HYPERLINK("http://example.org","x")')
    db_session.add(risky)
    db_session.flush()
    db_session.add_all([Embryo(organization_id=admin_org_id, donor_id=risky.donor_id, stage=7, grade=1,
                               cane_number=cane) for cane in ("+1", "-2", "@SUM(A1)", "plain")])
    db_session.flush()
    _, rows = _export(client, lab, "embryos")
    assert {row["donor_tag"] for row in rows} == {"'=HYPERLINK(\"http://example.org\",\"x\")"}
    assert sorted(row["cane_number"] for row in rows) == ["'+1", "'-2", "'@SUM(A1)", "plain"]


def test_an_export_says_what_it_holds(client, lab, db_session, admin_org_id, donor):
    db_session.add_all([
        OPUSession(organization_id=admin_org_id, donor_id=donor.donor_id, opu_date=date(2026, 1, 10)),
        OPUSession(organization_id=admin_org_id, donor_id=donor.donor_id, opu_date=date(2026, 3, 10)),
    ])
    db_session.flush()
    description, rows = _export(client, lab, "opu-sessions", date_from="2026-03-01", date_to="2026-03-31")
    assert len(rows) == 1, "the date range applies to OPU sessions too"
    text = "\n".join(description)
    assert description[0].startswith("Ovulite export: opu-sessions")
    assert "Generated: " in text and "(UTC) by integrity_lab (embryologist)" in text
    assert "Filters: OPU date from 2026-03-01 to 2026-03-31" in description
    assert "Rows: 1" in description
    assert "Source: the Ovulite database of" in text
    everything, _ = _export(client, lab, "opu-sessions")
    assert "Filters: none: every record" in everything and "Rows: 2" in everything


def test_the_browser_may_read_an_exports_file_name(client, lab):
    """Without it the screen could not read Content-Disposition, and every export was saved undated."""
    response = client.get("/reports/export/embryos", headers={**lab, **ORIGIN})
    assert response.headers["content-disposition"].startswith('attachment; filename="ovulite-embryos-')
    assert "Content-Disposition" in response.headers["access-control-expose-headers"]


# ── SEC-18: error answers ─────────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def faulty_routes():
    """Two routes that fail the way a fault would, added for the test and removed after it."""
    def value_error():
        raise ValueError("C:/secret/path.py: row value 4471")

    def crash():
        raise RuntimeError("SELECT password_hash FROM users")

    before = list(app.router.routes)
    app.add_api_route("/__test/value-error", value_error)
    app.add_api_route("/__test/crash", crash)
    yield
    app.router.routes[:] = before


def test_an_uncaught_value_error_shows_no_text(client, faulty_routes):
    response = client.get("/__test/value-error")
    assert response.status_code == 400
    assert "secret" not in response.text and "4471" not in response.text
    assert response.json()["request_id"] == response.headers["X-Request-ID"]


def test_a_server_error_reaches_the_browser_with_cors_headers(client, faulty_routes):
    response = client.get("/__test/crash", headers=ORIGIN)
    assert response.status_code == 500
    assert response.headers.get("access-control-allow-origin") == ORIGIN["Origin"]
    assert "password_hash" not in response.text
    assert response.json()["request_id"] == response.headers["X-Request-ID"]
    assert "X-Request-ID" in response.headers.get("access-control-expose-headers", "")


def test_fixed_messages_carry_the_request_id(client, lab):
    response = client.get("/donors/999999", headers=lab)
    assert response.status_code == 404
    assert response.json() == {"detail": "Donor not found", "request_id": response.headers["X-Request-ID"]}


def test_a_refused_value_is_not_repeated_back(client, lab):
    response = client.post("/donors/", headers=lab, json={"tag_id": "D", "birth_weight_epd": "my-secret-value"})
    assert response.status_code == 422
    assert "my-secret-value" not in response.text
    assert set(response.json()["detail"][0]) == {"type", "loc", "msg"}


def test_the_literature_assistant_gives_a_fixed_message(client, auth_headers, monkeypatch):
    def failing(*_args, **_kwargs):
        raise ValueError("Model produced a citation outside the retrieved evidence: doc 17")

    monkeypatch.setattr("app.api.literature.answer_question", failing)
    response = client.post("/literature/query", headers=auth_headers, json={"question": "CL size and pregnancy?"})
    assert response.status_code == 502
    assert "doc 17" not in response.text and response.json()["request_id"]


def test_a_plain_request_id_from_the_caller_is_kept_and_anything_else_replaced(client, lab):
    assert client.get("/auth/me", headers={**lab, "X-Request-ID": "proxy-7f.3_a"}).headers["X-Request-ID"] == "proxy-7f.3_a"
    replaced = client.get("/auth/me", headers={**lab, "X-Request-ID": "x" * 65}).headers["X-Request-ID"]
    assert replaced != "x" * 65 and len(replaced) == 36
