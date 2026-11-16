"""Transfers with unresolved data-quality issues can be found and are marked in the list.

Two kinds: a stored value that breaks an entry rule (data_issues), and a question an import recorded instead of
resolving (case_metadata review flags, counted as open_questions). Both stay visible; the filter only narrows.
"""
from datetime import date

from datetime import datetime, timezone

from app.models import CaseMetadata, ETTransfer, ReviewFlag
from app.services.review_flags import sync_from_cases


def seed(db_session, organization_id):
    def add(number, **values):
        transfer = ETTransfer(organization_id=organization_id, et_number=number, et_date=date(2025, 6, 1), **values)
        db_session.add(transfer)
        db_session.flush()
        return transfer

    add(8001, pc1_date=date(2025, 7, 1), pc1_result="Open")
    add(8002, pc2_date=date(2026, 3, 1), pc2_result="Calved")
    flagged = add(8003, pc1_date=date(2025, 7, 1), pc1_result="Pregnant")
    resolved = add(8004, pc1_date=date(2025, 7, 1), pc1_result="Open")
    for transfer, status in ((flagged, "awaiting veterinary confirmation"), (resolved, "resolved")):
        db_session.add(CaseMetadata(transfer_id=transfer.transfer_id, organization_id=organization_id,
                                    source_type="real_internal", source_reference="test", version=1, updated_by="test",
                                    data={"review_flags": [{"kind": "pc1_pregnant_pc2_open", "detail": "x",
                                                            "status": status}]}))
    db_session.flush()
    # Since migration 032 the questions are review_flags records, copied as an import does; "resolved" is a closed one.
    sync_from_cases(db_session, organization_id)
    closed = db_session.query(ReviewFlag).filter(ReviewFlag.transfer_id == resolved.transfer_id).one()
    closed.status, closed.action_taken, closed.closed_at = "Closed", "test", datetime.now(timezone.utc)
    db_session.flush()


def numbers(client, auth_headers, **params):
    response = client.get("/transfers/", params={"page_size": 100, **params}, headers=auth_headers)
    assert response.status_code == 200, response.text
    return {item["et_number"]: item for item in response.json()["items"]}, response.json()["total"]


def test_list_marks_both_kinds_of_issue(client, auth_headers, admin_org_id, db_session):
    seed(db_session, admin_org_id)
    items, total = numbers(client, auth_headers)
    assert total == 4
    assert items[8002]["data_issues"] and items[8002]["open_questions"] == 0
    assert items[8003]["open_questions"] == 1 and not items[8003]["data_issues"]
    assert items[8004]["open_questions"] == 0  # a resolved flag is not an open question
    assert not items[8001]["data_issues"] and items[8001]["open_questions"] == 0


def test_issue_filter_narrows_the_list(client, auth_headers, admin_org_id, db_session):
    seed(db_session, admin_org_id)
    assert numbers(client, auth_headers, issues="entry_rules")[1] == 1
    assert set(numbers(client, auth_headers, issues="entry_rules")[0]) == {8002}
    assert set(numbers(client, auth_headers, issues="open_questions")[0]) == {8003}
    items, total = numbers(client, auth_headers, issues="any")
    assert set(items) == {8002, 8003} and total == 2
    paged = client.get("/transfers/", params={"issues": "any", "page_size": 1, "page": 2}, headers=auth_headers).json()
    assert paged["total"] == 2 and paged["pages"] == 2 and [i["et_number"] for i in paged["items"]] == [8003]
    assert client.get("/transfers/", params={"issues": "bogus"}, headers=auth_headers).status_code == 422


def test_detail_carries_the_open_question_count(client, auth_headers, admin_org_id, db_session):
    seed(db_session, admin_org_id)
    items, _ = numbers(client, auth_headers)
    detail = client.get(f"/transfers/{items[8003]['transfer_id']}", headers=auth_headers)
    assert detail.status_code == 200 and detail.json()["open_questions"] == 1
