"""Regression: every written field keeps a limit (SRS SEC-14, SEC-18, FR4.28; the validation audit of 25 November, DEC-151).

3,702 wrong values sent to every form found 223 that were saved or came back as a server error: an empty donor tag, an OPU session
in the year 1850, 99,999 follicles, a text longer than its column, an estimate for a heat day of 500. The limits are
written once (`app/schemas/rules.py`), what a column can hold is refused on every flush (`app/services/column_limits.py`), and a new
request field with no limit fails the first three tests.
"""
import datetime as dt
import typing

import pytest
from pydantic import ValidationError
from sqlalchemy import String

from app.models import Donor, Recipient, Technician
from app.services.column_limits import CannotBeStored, problem

from .test_integrity_and_errors import _body_models
from .two_organizations import add_user, headers, login

TODAY = dt.date.today()
AHEAD, YEAR_1850 = str(TODAY + dt.timedelta(days=30)), "1850-01-01"

# A password has its own rule (tests/regression/test_password_rule.py); a token and a file's text are read, not kept as a name.
NOT_A_NAME = {"GoogleAuthRequest.token", "Inspect.csv_text", "Preview.csv_text", "InvitationAccept.password", "UserCreate.password",
              "PasswordChange.current_password", "PasswordChange.new_password", "ResetPassword.new_password",
              "TrackAsk.tracking_code"}  # a code, read by order_tracking.normalise() (DEC-191)
# Checked by the route itself, whose refusal is tested below or in tests/regression/test_field_rules.py (today to a year ahead).
CHECKED_BY_ITS_ROUTE = {"PlannedTransferCreate.planned_date"}
SAID_BY_ITS_ROUTE = {"AnimalStatusChangeRequest.reason"}  # "Give the reason": tests/regression/test_animal_status.py


def _kinds(annotation) -> set:
    origin = typing.get_origin(annotation)
    if origin is typing.Annotated:
        return _kinds(typing.get_args(annotation)[0])
    if origin is typing.Union or str(origin) == "<class 'types.UnionType'>":
        return set().union(*[_kinds(a) for a in typing.get_args(annotation) if a is not type(None)])
    return {annotation}


def _refuses(model, field: str, value) -> bool:
    try:
        model.model_validate({field: value})
    except ValidationError as error:
        return any(e["loc"] and e["loc"][0] == field and e["type"] != "missing" for e in error.errors())
    return False


def _fields(*kinds):
    """(model, field, name) for the request fields of these types. An `*Update` is checked as its Create is (checked_changes)."""
    for model in _body_models():
        for field, info in model.model_fields.items():
            if any(getattr(k, "__name__", "") in kinds for k in _kinds(info.annotation)):
                yield model, field, f"{model.__name__}.{field}", info


def test_every_required_text_must_be_written():
    missing = {name for model, field, name, info in _fields("str") if info.is_required() and not _refuses(model, field, "   ")}
    assert missing <= NOT_A_NAME | SAID_BY_ITS_ROUTE, missing - NOT_A_NAME


def test_every_date_has_limits():
    missing = {name for model, field, name, _ in _fields("date") if not model.__name__.endswith(("Update", "Change"))
               and not (_refuses(model, field, "0001-01-01") and _refuses(model, field, "9999-12-31"))}
    assert missing <= CHECKED_BY_ITS_ROUTE, missing - CHECKED_BY_ITS_ROUTE


def test_every_number_has_limits():
    missing = {name for model, field, name, _ in _fields("int", "float", "Decimal") if not field.endswith("_id")
               and not model.__name__.endswith("Update") and not (_refuses(model, field, 10 ** 20) and _refuses(model, field, -(10 ** 20)))}
    assert missing == set()


@pytest.fixture
def who(client, db_session, admin_org_id, auth_headers):
    out = {"admin": auth_headers}
    for name, role in (("lab", "embryologist"), ("vet", "veterinarian")):
        add_user(db_session, admin_org_id, f"rules_{name}", role)
        out[name] = headers(login(client, f"rules_{name}"))
    return out


@pytest.fixture
def made(client, who):
    def record(role, path, body, key):
        answer = client.post(path, headers=who[role], json=body)
        assert answer.status_code == 201, answer.text
        return answer.json()[key]
    donor = record("lab", "/donors/", {"tag_id": "RULES-D"}, "donor_id")
    opu = record("vet", "/opu-sessions/", {"donor_ids": [donor], "opu_date": str(TODAY - dt.timedelta(days=20)), "oocytes_recovered": 10}, "opu_id")
    protocol = record("admin", "/protocols/", {"name": "RULES-P"}, "protocol_id")
    return {"donor": donor, "opu": opu, "protocol": protocol, "recipient": record("vet", "/recipients/", {"tag_id": "RULES-R"}, "recipient_id"),
            "embryo": record("lab", "/embryos/", {"origin": "Brought in", "stage": 7, "grade": 1}, "embryo_id"), "client": record("admin", "/clients/", {"name": "RULES-C"}, "client_id"),
            "order": None}


LONG = "x" * 10_000
WRONG = [  # role, path, a right body, what is wrong with it
    ("lab", "/donors/", {"tag_id": "A"}, {"tag_id": ""}), ("lab", "/donors/", {"tag_id": "A"}, {"tag_id": "   "}), ("lab", "/donors/", {"tag_id": "A"}, {"tag_id": LONG}),
    ("lab", "/donors/", {"tag_id": "A"}, {"breed": LONG}), ("lab", "/donors/", {"tag_id": "A"}, {"birth_weight_epd": 1e30}), ("lab", "/donors/", {"tag_id": "A"}, {"birth_weight_epd": "NaN"}),
    ("lab", "/sires/", {"name": "A"}, {"name": "   "}), ("lab", "/sires/", {"name": "A"}, {"semen_type": "Magic"}), ("lab", "/sires/", {"name": "A"}, {"breed": LONG}),
    ("vet", "/recipients/", {"tag_id": "A"}, {"tag_id": ""}), ("vet", "/recipients/", {"tag_id": "A"}, {"cow_or_heifer": "Dog"}), ("vet", "/recipients/", {"tag_id": "A"}, {"reproductive_status": "Happy"}),
    ("vet", "/recipients/", {"tag_id": "A"}, {"birth_date": AHEAD}), ("vet", "/recipients/", {"tag_id": "A"}, {"birth_date": YEAR_1850}), ("vet", "/recipients/", {"tag_id": "A"}, {"farm_location": LONG}),
    ("admin", "/technicians/", {"name": "A"}, {"name": "  "}), ("admin", "/technicians/", {"name": "A"}, {"name": LONG}), ("admin", "/technicians/", {"name": "A"}, {"role": LONG}),
    ("admin", "/clients/", {"name": "A"}, {"contact_email": "ali-at-farm"}), ("admin", "/clients/", {"name": "A"}, {"contact_phone": "call me"}),
    ("admin", "/laboratories/", {"name": "A"}, {"city": LONG}), ("admin", "/laboratories/", {"name": "A"}, {"contact_email": "x"}), ("admin", "/laboratories/", {"name": "A"}, {"contact_phone": "call me"}),
    ("admin", "/protocols/", {"name": "A"}, {"name": "  "}), ("admin", "/protocols/", {"name": "A"}, {"name": LONG}),
    ("admin", "/lists/culture_medium", {"name": "A"}, {"name": "  "}),
    ("vet", "/opu-sessions/", "opu", {"opu_date": AHEAD}), ("vet", "/opu-sessions/", "opu", {"opu_date": YEAR_1850}), ("vet", "/opu-sessions/", "opu", {"total_follicles": 99_999}),
    ("vet", "/opu-sessions/", "opu", {"total_follicles": 2 ** 31}), ("vet", "/opu-sessions/", "opu", {"viable_oocytes": -1}), ("vet", "/opu-sessions/", "opu", {"farm_location": LONG}),
    ("lab", "/ivf-batches/", "ivf", {"ivf_date": AHEAD}), ("lab", "/ivf-batches/", "ivf", {"blastocysts": -1}), ("lab", "/ivf-batches/", "ivf", {"degenerated_embryos": 99_999}),
    ("lab", "/ivf-batches/", "ivf", {"semen_batch": LONG}),
    ("lab", "/lab/opu-sessions/{opu}/ivm-batches", {"oocytes_in": 1}, {"mature_oocytes_out": 6}), ("lab", "/lab/opu-sessions/{opu}/ivm-batches", {}, {"ivm_date": AHEAD}),
    ("lab", "/lab/opu-sessions/{opu}/ivm-batches", {}, {"medium_lot": LONG}),
    ("lab", "/embryos/", {"origin": "Brought in"}, {"opu_date": AHEAD}), ("lab", "/embryos/", {"origin": "Brought in"}, {"freezing_date": YEAR_1850}),
    ("lab", "/embryos/", {"origin": "Brought in"}, {"storage_end_date": "9999-12-31"}), ("lab", "/embryos/", {"origin": "Brought in"}, {"cane_number": LONG}),
    ("lab", "/lab/embryos/{embryo}/observations", {"observation_date": str(TODAY), "day_number": 7}, {"observation_date": AHEAD}),
    ("lab", "/embryos/{embryo}/release", {"released_on": str(TODAY), "released_to": "Someone"}, {"released_to": "   "}),
    ("admin", "/vet/protocols/{protocol}/steps", {"day_offset": 0, "step_name": "CIDR"}, {"step_name": "  "}), ("admin", "/vet/protocols/{protocol}/steps", {"day_offset": 0, "step_name": "CIDR"}, {"dosage": LONG}),
    ("vet", "/vet/recipients/{recipient}/evaluations", {"evaluation_date": str(TODAY)}, {"evaluation_date": AHEAD}), ("vet", "/vet/recipients/{recipient}/evaluations", {"evaluation_date": str(TODAY)}, {"evaluation_date": YEAR_1850}),
    ("vet", "/vet/enrollments", "enrol", {"start_date": YEAR_1850}), ("vet", "/vet/enrollments", "enrol", {"start_date": "9999-12-31"}),
    ("vet", "/transfers/", "transfer", {"heat_day": 99}), ("vet", "/transfers/", "transfer", {"heat_day": -7}), ("vet", "/transfers/", "transfer", {"days_in_pregnancy": 99_999}),
    ("vet", "/transfers/", "transfer", {"et_number": 10 ** 20}), ("vet", "/transfers/", "transfer", {"lab": LONG}), ("vet", "/transfers/", "transfer", {"assistant_name": LONG}),
    ("vet", "/inseminations/", "insemination", {"insemination_time": "25:99"}),
    ("vet", "/predict/pregnancy", "estimate", {"bc_score": 99}), ("vet", "/predict/pregnancy", "estimate", {"bc_score": "NaN"}), ("vet", "/predict/pregnancy", "estimate", {"heat_day": 500}),
    ("vet", "/predict/pregnancy", "estimate", {"days_opu_to_et": -5}), ("vet", "/predict/pregnancy", "estimate", {"donor_bw_epd": 1e30}), ("vet", "/predict/pregnancy", "estimate", {"cl_side": "Up"}),
    ("vet", "/predict/pregnancy", "estimate", {"fresh_or_frozen": "Warm"}),
    ("admin", "/clients/{client}/research-consent", {"given": True}, {"consent_on": YEAR_1850}),
    ("vet", "/reports/export-note", {"dataset": "x", "rows": 1}, {"dataset": "  "}), ("vet", "/reports/export-note", {"dataset": "x", "rows": 1}, {"filters": "a\x00b"}),
]


def _body(name, made):
    ago = str(TODAY - dt.timedelta(days=19))
    return {"opu": {"donor_ids": [made["donor"]], "opu_date": ago}, "ivf": {"opu_id": made["opu"], "ivf_date": ago},
            "enrol": {"recipient_id": made["recipient"], "protocol_id": made["protocol"], "start_date": ago},
            "transfer": {"et_number": 909_090, "et_date": ago, "recipient_id": made["recipient"]},
            "insemination": {"recipient_id": made["recipient"], "decision": "Inseminated", "insemination_date": ago},
            "estimate": {"cl_measure_mm": 20, "embryo_stage": 7, "heat_day": 7, "protocol_name": "CIDR", "fresh_or_frozen": "Fresh"}}[name]


def test_a_wrong_value_is_refused_with_a_message_and_nothing_is_saved(client, who, made, db_session):
    """One session for the whole table: the sign-ins are the slow part."""
    wrong = []
    before = {m: db_session.query(m).count() for m in (Donor, Recipient, Technician)}
    for role, path, body, change in WRONG:
        right = dict(_body(body, made) if isinstance(body, str) else body)
        answer = client.post(path.format(**made), headers=who[role], json={**right, **change})
        field = next(iter(change))
        if answer.status_code != 422 or not answer.json().get("detail"):
            wrong.append((path, field, str(change[field])[:20], answer.status_code, answer.text[:120]))
        db_session.expunge_all()  # the tests share one session across requests: drop what was refused
    assert wrong == []
    assert {m: db_session.query(m).count() for m in before} == before


def test_right_values_at_the_limits_are_accepted(client, who, made):
    for role, path, body in (
        ("lab", "/donors/", {"tag_id": "x" * 50}), ("vet", "/recipients/", {"tag_id": "LIMIT-1", "birth_date": str(TODAY), "cow_or_heifer": "Heifer", "reproductive_status": ""}),
        ("lab", "/sires/", {"name": "LIMIT", "semen_type": ""}), ("vet", "/opu-sessions/", {"donor_ids": [made["donor"]], "opu_date": str(TODAY), "total_follicles": 500, "oocytes_recovered": 500}),
        ("admin", "/clients/", {"name": "LIMIT", "contact_phone": "0300-1234567 / 042 35761234", "contact_email": ""}),
        ("vet", "/vet/enrollments", {"recipient_id": made["recipient"], "protocol_id": made["protocol"], "start_date": str(TODAY + dt.timedelta(days=60))}),
    ):
        answer = client.post(path, headers=who[role], json=body)
        assert answer.status_code == 201, (path, answer.text)


def test_an_edit_keeps_the_same_limits(client, who, made):
    for path, change in ((f"/donors/{made['donor']}", {"tag_id": "  "}), (f"/donors/{made['donor']}", {"breed": LONG}), (f"/opu-sessions/{made['opu']}", {"total_follicles": 99_999}),
                         (f"/embryos/{made['embryo']}", {"storage_end_date": "0001-01-01"})):
        answer = client.put(path, headers=who["vet" if path.startswith("/opu-sessions/") else "lab"], json=change)  # DEC-178
        assert answer.status_code == 422, (path, change, answer.text)


def test_a_client_code_is_the_servers_and_is_never_written_by_a_request(client, who, made):
    """DEC-171: CL-1, CL-2 ... are given on save; a request that writes a code is refused, never a server error."""
    assert client.post("/clients/", headers=who["admin"], json={"name": "With code", "code": "VT-1"}).status_code == 422
    answer = client.put(f"/clients/{made['client']}", headers=who["admin"], json={"code": "VT-1"})
    assert answer.status_code == 422, answer.text


def test_clients_saved_without_a_code_take_two_different_codes(client, who):
    codes = {client.post("/clients/", headers=who["admin"], json={"name": f"No code {n}"}).json()["code"] for n in range(2)}
    assert len(codes) == 2 and all(code.startswith("CL-") for code in codes)  # DEC-171


def test_a_page_no_list_reaches_is_refused(client, who):
    for path in ("/donors/", "/transfers/", "/embryos/", "/admin/users", "/orders/", "/audit/events"):
        assert client.get(path, headers=who["admin"], params={"page": 10 ** 20}).status_code == 422, path
    assert client.get("/review-flags/", headers=who["admin"], params={"offset": 10 ** 20}).status_code == 422


def test_a_transfer_is_planned_from_today_to_a_year_ahead(client, who, made):
    """The rule of `PlannedTransferCreate.planned_date` is its route's: no test held it until the rules were broken one by one."""
    for days, code in ((-1, 422), (0, 201), (400, 422)):
        recipient = client.post("/recipients/", headers=who["vet"], json={"tag_id": f"PLAN-{days}"}).json()["recipient_id"]
        embryo = client.post("/embryos/", headers=who["lab"], json={"origin": "Brought in", "stage": 7, "grade": 1, "status": "Transferable"}).json()["embryo_id"]
        answer = client.post("/vet/planned-transfers", headers=who["vet"], json={"recipient_id": recipient, "embryo_id": embryo, "planned_date": str(TODAY + dt.timedelta(days=days))})
        assert answer.status_code == code, (days, answer.text)


def test_an_empty_import_file_is_refused(client, who):
    answer = client.post("/intake/read", headers=who["admin"], files={"file": ("a.csv", b"", "text/csv")})
    assert answer.status_code == 422 and "empty" in answer.text


def test_what_a_column_cannot_hold_is_refused_whoever_writes_it(db_session, admin_org_id):
    db_session.add(Technician(organization_id=admin_org_id, name=LONG))
    with pytest.raises(CannotBeStored) as refused:
        db_session.flush()
    db_session.rollback()
    assert "at most" in str(refused.value) and "xxx" not in str(refused.value)  # the limit, never the value (SEC-18)
    assert problem(String(5), "123456") and not problem(String(5), "12345") and problem(String(5), "a\x00")
