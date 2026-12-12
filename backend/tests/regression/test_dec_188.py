"""An embryo's code, EM-<year>-<nnnn> (the review's item 12, the owner's choice of 12 December 2026, DEC-188)."""
from __future__ import annotations

from datetime import date

from app.models.embryo import Embryo
from app.services import embryo_codes


def _embryo(client, h, **extra):
    body = {"origin": "Brought in", "status": "Transferable", "fresh_or_frozen": "Fresh", **extra}
    response = client.post("/embryos/", headers=h, json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_a_new_embryo_is_given_the_next_code_of_its_year(client, auth_headers, db_session, admin_org_id):
    year = date.today().year
    first, second = _embryo(client, auth_headers), _embryo(client, auth_headers)
    n = embryo_codes.NUMBERED.match(first["code"])
    assert n and int(n.group(1)) == year, first["code"]
    assert second["code"] == embryo_codes.code_for(year, int(n.group(2)) + 1)

    # A request never writes it.
    refused = client.post("/embryos/", headers=auth_headers, json={"origin": "Brought in", "code": "EM-1999-0001"})
    assert refused.status_code == 422

    # A voided embryo keeps its number: the next one is not given again.
    gone = db_session.get(Embryo, second["embryo_id"])
    assert client.delete(f"/embryos/{gone.embryo_id}", headers=auth_headers,
                         params={"reason": "Entered twice"}).status_code in (200, 204)
    third = _embryo(client, auth_headers)
    assert third["code"] == embryo_codes.code_for(year, int(n.group(2)) + 2)

    # Found by its code, and every screen can name an embryo it knows only by number.
    found = client.get("/embryos/", headers=auth_headers, params={"code": first["code"].lower()}).json()["items"]
    assert [e["embryo_id"] for e in found] == [first["embryo_id"]]
    codes = {c["embryo_id"]: c["code"] for c in client.get("/embryos/codes", headers=auth_headers).json()}
    assert codes[first["embryo_id"]] == first["code"] and codes[third["embryo_id"]] == third["code"]


def test_the_year_is_the_opu_days_and_a_frozen_straw_says_the_code(client, auth_headers, db_session, admin_org_id):
    old = Embryo(organization_id=admin_org_id, origin="Brought in", opu_date=date(2024, 3, 9), fresh_or_frozen="Fresh",
                 status="Transferable")
    db_session.add(old)
    db_session.flush()
    assert embryo_codes.NUMBERED.match(old.code).group(1) == "2024"
    assert embryo_codes.label(old) == old.code

    fresh = _embryo(client, auth_headers)
    frozen = client.post(f"/embryos/{fresh['embryo_id']}/freeze", headers=auth_headers,
                         json={"freezing_date": date.today().isoformat(), "freezing_method": "Vitrification"})
    assert frozen.status_code in (200, 201), frozen.text
    bank = client.get(f"/embryos/{fresh['embryo_id']}/bank", headers=auth_headers).json()
    assert (bank["code"], bank["straw_label"]) == (fresh["code"], fresh["code"])
