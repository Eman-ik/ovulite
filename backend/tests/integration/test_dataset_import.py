"""OVULITE_DATASETS importer: schema validation, repeat imports, and the open questions it must not resolve.

Runs against the test suite's in-memory SQLite; no real database is opened.
"""
import csv
from collections import Counter
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.models import (
    CalvingRecord, CaseMetadata, ETTransfer, IntakeBatch, Organization, PregnancyCheck, Sire, TransferProvenance,
)
from app.services.dataset_import import AWAITING, apply_plan, build_plan, validate_plan
from scripts.import_ovulite_datasets import main as cli

DATASETS = Path(__file__).resolve().parents[3] / "OVULITE_DATASETS"
pytestmark = pytest.mark.skipif(not DATASETS.is_dir(), reason="OVULITE_DATASETS/ is not present")


def transfers_csv():
    with (DATASETS / "embryo_transfers.csv").open(encoding="utf-8-sig") as handle:
        return {row["transfer_id"]: row for row in csv.DictReader(handle)}


@pytest.fixture(scope="module")
def plan():
    return build_plan(DATASETS)


@pytest.fixture
def imported(db_session, plan):
    org = Organization(name="Dataset import test", slug="dataset-import-test")
    db_session.add(org)
    db_session.flush()
    result = apply_plan(plan, db_session, org.organization_id)
    return db_session, org.organization_id, result


def by_record(db, org_id):
    """Transfer and case metadata keyed by dataset record id (ET-0001 ...)."""
    rows = db.query(ETTransfer, CaseMetadata).join(CaseMetadata, CaseMetadata.transfer_id == ETTransfer.transfer_id) \
        .filter(ETTransfer.organization_id == org_id).all()
    return {meta.data["dataset_record"]: (transfer, meta) for transfer, meta in rows}


def test_plan_fits_the_schema(plan):
    validation = validate_plan(plan)
    assert validation["errors"] == []
    # SRS FR2.45 (Phase 4b): every table is checked against the screens' rules. Three IVF batches break one (more
    # cleaved than used, more blastocysts than cleaved); they import as recorded, flagged and marked needs review.
    assert {(w["table"], w["message"]) for w in validation["warnings"]} == {
        ("ivf_batches", "API rule: cleaved_embryos cannot exceed oocytes_used"),
        ("ivf_batches", "API rule: blastocysts cannot exceed cleaved_embryos")}
    assert len(validation["warnings"]) == 3
    assert len(plan.rows["et_transfers"]) == 931


def test_validation_catches_rows_the_database_would_refuse(plan):
    """The offline check must fail on the faults it claims to detect, or a clean result means nothing."""
    trial = build_plan(DATASETS)
    trial.rows["et_transfers"][0].values["pc1_result"] = "Non Pregnant"
    trial.rows["et_transfers"][1].values["assistant_name"] = "x" * 101
    trial.rows["embryos"][0].values["stage"] = 12
    trial.rows["pregnancy_checks"][0].values["check_date"] = None
    trial.rows["sires"][1].values["name"] = trial.rows["sires"][0].values["name"]
    trial.rows["et_transfers"][2].values["pc1_date"] = date(2000, 1, 1)
    validation = validate_plan(trial)
    columns = {(e["table"], e["column"]) for e in validation["errors"]}
    assert {("et_transfers", "pc1_result"), ("et_transfers", "assistant_name"), ("embryos", "stage"),
            ("pregnancy_checks", "check_date"), ("sires", "name")} <= columns
    assert any("precede transfer" in w["message"] for w in validation["warnings"])


def test_blank_heat_is_recorded_as_not_observed(plan):
    """DEC-90: in the ET Summary workbook a blank Heat cell means heat was not observed (the owner's rule)."""
    values = [row.values["heat_observed"] for row in plan.rows["et_transfers"]]
    assert values.count(True) == 347
    assert values.count(False) == 584
    assert None not in values


def test_second_import_inserts_nothing(imported, plan):
    db, org_id, first = imported
    assert first.counts["et_transfers"]["inserted"] == 931
    assert first.conflicts == []
    second = apply_plan(plan, db, org_id)
    assert sum(c["inserted"] for c in second.counts.values()) == 0
    assert second.conflicts == []
    assert second.counts["et_transfers"]["existing"] == 931
    assert db.query(ETTransfer).filter_by(organization_id=org_id).count() == 931
    assert db.query(IntakeBatch).filter_by(organization_id=org_id).count() == 1


def test_recorded_pregnancy_words_keep_their_meaning(imported):
    db, org_id, _ = imported
    pc1 = Counter(r for r, in db.query(ETTransfer.pc1_result).filter_by(organization_id=org_id))
    # "Open" is the workbook's word for not pregnant; blank stays blank rather than becoming a result.
    assert pc1 == {"Open": 656, "Pregnant": 263, "Recheck": 4, None: 8}


def test_pregnant_then_open_is_not_classified_as_a_loss(imported):
    db, org_id, _ = imported
    rows = transfers_csv()
    flagged = [tid for tid, row in rows.items() if row["followup_conflict"]]
    assert len(flagged) == 46
    cases = by_record(db, org_id)
    written = [tid for tid in flagged if rows[tid]["pregnancy_loss"] == "Yes"]
    assert len(written) == 2  # ET 278 "Abort at 167 Day", ET 366 "Abort at 150 Day"
    for tid in flagged:
        transfer, meta = cases[tid]
        outcomes = [(c.outcome, c.calving_date) for c in db.query(CalvingRecord).filter_by(transfer_id=transfer.transfer_id)]
        # The pattern alone is never a loss. Where the register writes the loss itself, it is kept as written, with no
        # date (migration 022).
        assert outcomes == ([("Abortion", None)] if tid in written else [])
        checks = {c.check_date: c.result for c in db.query(PregnancyCheck).filter_by(transfer_id=transfer.transfer_id)}
        assert "Lost" not in checks.values()
        assert checks.get(transfer.pc2_date) == "Open"
        flags = [f for f in meta.data["review_flags"] if f["kind"] == "pc1_pregnant_pc2_open"]
        assert flags and flags[0]["status"] == AWAITING
        assert meta.data["pregnancy_loss_date"] is None


def test_client_report_differences_stay_flagged(imported):
    db, org_id, _ = imported
    rows = transfers_csv()
    flags = [(tid, f) for tid, (_, meta) in by_record(db, org_id).items()
             for f in meta.data["review_flags"] if f["kind"] == "client_report_differs"]
    assert len(flags) == 47
    assert all(f["status"] == AWAITING for _, f in flags)
    # The register's value is what was imported, not the client's.
    cases = by_record(db, org_id)
    for tid, _ in flags:
        recorded = rows[tid]["pc1_result_recorded"] or None
        assert cases[tid][0].pc1_result == recorded


def test_possible_duplicate_sires_are_not_merged(imported):
    db, org_id, _ = imported
    sires = {s.name: s for s in db.query(Sire).filter_by(organization_id=org_id)}
    assert len(sires) == 43
    assert {"062 Lotto", "062 M Lotto"} <= set(sires)
    assert sum(1 for s in sires.values() if s.notes and "Possibly the same bull" in s.notes) == 18


def test_ambiguous_clients_are_kept_as_recorded(imported):
    db, org_id, _ = imported
    rows = transfers_csv()
    cases = by_record(db, org_id)
    shared = [tid for tid, row in rows.items() if row["client_id"] == "CL-HAROON-AHMAD"]
    assert shared
    for tid in shared:
        data = cases[tid][1].data
        assert data["client_as_recorded"] == rows[tid]["client_as_recorded"]
        assert any(f["kind"] == "ambiguous_client" for f in data["review_flags"])


def test_every_transfer_traces_to_its_workbook_row(imported):
    db, org_id, _ = imported
    transfer, meta = by_record(db, org_id)["ET-0001"]
    provenance = db.query(TransferProvenance).filter_by(transfer_id=transfer.transfer_id).one()
    assert provenance.source_row == 2
    assert "sheet 'ET Data', row 2" in meta.source_reference
    batch = db.query(IntakeBatch).filter_by(batch_id=provenance.batch_id).one()
    # The intake history page renders these keys.
    assert {"total", "accepted", "rejected", "duplicate", "incomplete", "rows"} <= set(batch.report)
    assert batch.report["accepted"] == 931
    assert "sha256" in batch.raw_csv


def test_existing_values_are_kept_and_conflicts_skipped(imported, plan):
    db, org_id, _ = imported
    cases = by_record(db, org_id)
    first, second, third = cases["ET-0001"][0], cases["ET-0002"][0], cases["ET-0003"][0]
    first.pc1_result = "Recheck"
    second.et_date = date(2020, 1, 1)
    assistant = third.assistant_name
    third.assistant_name = None
    db.flush()

    result = apply_plan(plan, db, org_id)
    assert first.pc1_result == "Recheck"
    assert {"table": "et_transfers", "record_id": "ET-0001", "column": "pc1_result",
            "database": "Recheck", "dataset": "Pregnant"} in result.conflicts
    assert any(s["table"] == "et_transfers" and s["record_id"] == "ET-0002" for s in result.skipped)
    assert db.query(ETTransfer).filter_by(organization_id=org_id, et_number=2).count() == 1
    assert third.assistant_name is None

    apply_plan(plan, db, org_id, fill_missing=True)
    assert third.assistant_name == assistant
    assert first.pc1_result == "Recheck"


def test_values_a_narrow_column_rounds_are_reported_not_hidden(db_session, plan, monkeypatch):
    """A column narrower than the records: et_transfers.cl_measure_mm was NUMERIC(5,1) until migration 020.

    The first import on PostgreSQL stored ten recorded CL sizes such as 10.25 mm as 10.3 without an error, and the
    repeat import then reported each as a difference. Rounding must be listed once, and the recorded value kept.
    SQLite has no such limit, so the narrow scale is simulated; it still guards any column narrower than its data.
    """
    import app.services.dataset_import as importer
    monkeypatch.setattr(importer, "_numeric_scales", lambda session: {"et_transfers": {"cl_measure_mm": 1}})
    org = Organization(name="Rounding test", slug="rounding-test")
    db_session.add(org)
    db_session.flush()
    first = apply_plan(plan, db_session, org.organization_id)
    rounded = {r["record_id"]: r for r in first.rounded}
    assert len(rounded) == 10
    assert rounded["ET-0150"]["recorded"] == "10.25" and rounded["ET-0150"]["stored"] == "10.3"
    transfer, meta = by_record(db_session, org.organization_id)["ET-0150"]
    assert Decimal(str(transfer.cl_measure_mm)) == Decimal("10.3")
    assert meta.data["cl_size_mm"] == "10.25"
    second = apply_plan(plan, db_session, org.organization_id)
    assert second.conflicts == []


def test_the_cl_column_holds_every_recorded_size(db_session, plan):
    """Since migration 020 (NUMERIC(5,2), SRS DR-1) nothing is rounded: the ten sizes recorded to 0.01 mm are kept."""
    org = Organization(name="Precision test", slug="precision-test")
    db_session.add(org)
    db_session.flush()
    result = apply_plan(plan, db_session, org.organization_id)
    assert result.rounded == []
    transfer, meta = by_record(db_session, org.organization_id)["ET-0150"]
    assert Decimal(str(transfer.cl_measure_mm)) == Decimal("10.25") == Decimal(meta.data["cl_size_mm"])


def test_pooled_sessions_are_imported_with_their_donors(db_session, plan):
    """Migration 021 (DEC-94): the 135 pooled sessions and their IVF batches are no longer held back. A session is
    found again by its donors and date, so a repeat import inserts nothing."""
    from app.models import OPUSession

    org = Organization(name="Pooled test", slug="pooled-test")
    db_session.add(org)
    db_session.flush()
    first = apply_plan(plan, db_session, org.organization_id)
    assert first.counts["opu_sessions"]["inserted"] == 272
    assert first.counts["opu_session_donors"]["inserted"] == 270
    assert first.counts["ivf_batches"]["inserted"] == 161
    pooled = db_session.query(OPUSession).filter_by(organization_id=org.organization_id, donor_id=None).all()
    assert len(pooled) == 135 and all(s.pooled and len(s.donor_links) == 2 for s in pooled)
    assert {h["reason"] for h in plan.held_back if h["dataset"] == "opu_sessions"} == {
        "No OPU date recorded; opu_sessions.opu_date is required."}
    second = apply_plan(plan, db_session, org.organization_id)
    assert all(counts["inserted"] == 0 for counts in second.counts.values())


def test_undated_losses_and_calvings_are_imported_without_a_date(db_session, plan):
    """Migration 022 (DEC-94): the 12 losses given only as an age and the 10 undated calvings are stored, with the
    register's words and no date; none is estimated."""
    from app.models import CalvingRecord

    org = Organization(name="Undated test", slug="undated-test")
    db_session.add(org)
    db_session.flush()
    apply_plan(plan, db_session, org.organization_id)
    rows = db_session.query(CalvingRecord).filter_by(organization_id=org.organization_id).all()
    undated = [r for r in rows if r.calving_date is None]
    assert len(rows) == 23 and len(undated) == 22
    assert all(r.date_basis == "not_recorded" and r.recorded_as and r.gestation_days is None for r in undated)
    outcomes = sorted(r.outcome for r in undated)
    assert outcomes.count("Abortion") == 12 and outcomes.count("Live Birth") == 8 and outcomes.count("Stillbirth") == 2
    assert {r.recorded_as for r in undated if r.outcome == "Abortion"} >= {"Abort 152 days", "Abort at 167 Day"}


def test_clients_are_imported_and_linked(db_session, plan):
    """Migration 023 (DEC-94): the 35 clients of clients.csv, 592 transfers and 9 farms linked to theirs. The six that
    may be another client stay separate rows. Links that are empty on rows already in the database are filled."""
    from app.models import Client, ETTransfer, Laboratory

    org = Organization(name="Client test", slug="client-test")
    db_session.add(org)
    db_session.flush()
    apply_plan(plan, db_session, org.organization_id)
    clients = db_session.query(Client).filter_by(organization_id=org.organization_id).all()
    assert len(clients) == 35 and len({c.code for c in clients}) == 35
    # DEC-171: the dataset's id is source_code; the code is the server's CL-n.
    assert {"CL-AHMAD", "CL-DAYZEE-FAHAD", "CL-FAIZAN-MAIDAN"} <= {c.source_code for c in clients}
    assert all(c.code.removeprefix("CL-").isdigit() for c in clients)
    linked = db_session.query(ETTransfer).filter(ETTransfer.organization_id == org.organization_id,
                                                 ETTransfer.client_id.isnot(None))
    assert linked.count() == 592
    farms = db_session.query(Laboratory).filter(Laboratory.organization_id == org.organization_id,
                                                Laboratory.client_id.isnot(None)).count()
    assert farms == 9
    # A database imported before migration 023 has transfers with no client: a repeat import links them.
    for transfer in linked.limit(5):
        transfer.client_id = None
    db_session.flush()
    again = apply_plan(plan, db_session, org.organization_id)
    assert again.counts["et_transfers"]["filled"] == 5 and again.counts["clients"]["inserted"] == 0
    assert linked.count() == 592


def test_inseminations_are_imported_without_the_cycles_the_owner_removed(db_session, plan):
    """Migration 024 (DEC-96): 57 cycles in ai_records.csv. The owner removed 19 (18 naming an insemination step with no
    technician, sire or result, and one result with no insemination), so 38 are imported: 23 inseminations and 15 with
    no decision recorded, with 120 treatment steps and 19 results (14 pregnant, 5 open). A repeat inserts nothing."""
    from app.models import InseminationCheck, InseminationCycle, InseminationTreatment

    org = Organization(name="Insemination test", slug="insemination-test")
    db_session.add(org)
    db_session.flush()
    apply_plan(plan, db_session, org.organization_id)
    cycles = db_session.query(InseminationCycle).filter_by(organization_id=org.organization_id).all()
    decisions = sorted(c.decision for c in cycles)
    assert len(cycles) == 38 and decisions.count("Inseminated") == 23 and decisions.count("Not recorded") == 15
    assert not {"AI-001", "AI-021", "AI-056"} & {c.code for c in cycles}
    results = sorted(c.result for c in db_session.query(InseminationCheck).filter_by(organization_id=org.organization_id))
    assert results.count("Pregnant") == 14 and results.count("Open") == 5
    assert db_session.query(InseminationTreatment).filter_by(organization_id=org.organization_id).count() == 120
    removed = [h for h in plan.held_back if h["dataset"] == "ai_records"]
    assert len(removed) == 19 and all("DEC-96" in h["reason"] for h in removed)
    again = apply_plan(plan, db_session, org.organization_id)
    assert all(again.counts[t]["inserted"] == 0
               for t in ("insemination_cycles", "insemination_treatments", "insemination_checks"))


def test_orders_and_their_lines_are_imported_with_reported_figures_apart(db_session, plan):
    """Migration 025 (DEC-97): 20 orders in the state their sheet records (11 Completed, 7 In progress, 2 New) with its
    words kept; 379 lines; the 13 transfers a line names link to it; the sheet's figures stay reported figures."""
    from app.models import ClientOrder, ClientOrderLine, ETTransfer

    org = Organization(name="Order test", slug="order-test")
    db_session.add(org)
    db_session.flush()
    apply_plan(plan, db_session, org.organization_id)
    orders = {o.code: o for o in db_session.query(ClientOrder).filter_by(organization_id=org.organization_id)}
    states = sorted(o.status for o in orders.values())
    assert len(orders) == 20 and (states.count("Completed"), states.count("In progress"), states.count("New")) == (11, 7, 2)
    palari = orders["ORD-PALARI"]
    assert (palari.pregnancies_ordered, palari.reported_first_check, palari.reported_second_check,
            palari.reported_remaining) == (37, 46, 37, 0)
    assert orders["ORD-MUZAMMIL"].status == "In progress" and "Two Aborted" in orders["ORD-MUZAMMIL"].status_recorded
    assert db_session.query(ClientOrderLine).filter_by(organization_id=org.organization_id).count() == 379
    linked = db_session.query(ETTransfer).filter(ETTransfer.organization_id == org.organization_id,
                                                 ETTransfer.order_line_id.isnot(None))
    assert linked.count() == 13
    # A database imported before migration 025: a repeat import links the transfers.
    for transfer in linked.limit(3):
        transfer.order_line_id = None
    db_session.flush()
    again = apply_plan(plan, db_session, org.organization_id)
    assert again.counts["client_orders"]["inserted"] == 0 and again.counts["client_order_lines"]["inserted"] == 0
    assert linked.count() == 13


def test_a_voided_transfer_is_not_imported_again(db_session, plan):
    """Migration 026 (DEC-98): the importer sees voided records, so a transfer voided as entered in error stays voided
    and is not brought back as a new one."""
    from datetime import datetime, timezone

    from app.models import ETTransfer

    org = Organization(name="Void test", slug="void-test")
    db_session.add(org)
    db_session.flush()
    apply_plan(plan, db_session, org.organization_id)
    transfer = db_session.query(ETTransfer).filter_by(organization_id=org.organization_id, et_number=150).one()
    transfer.voided_at, transfer.void_reason = datetime.now(timezone.utc), "entered in error"
    db_session.flush()
    again = apply_plan(plan, db_session, org.organization_id)
    assert again.counts["et_transfers"]["inserted"] == 0
    # Only while the importer runs: afterwards the session's reads leave voided records out again.
    assert "include_voided" not in db_session.info
    assert db_session.query(ETTransfer).filter_by(organization_id=org.organization_id, et_number=150).first() is None
    rows = db_session.query(ETTransfer).execution_options(include_voided=True).filter_by(
        organization_id=org.organization_id, et_number=150).all()
    assert len(rows) == 1 and rows[0].voided_at is not None


def test_imported_transfers_list_through_the_api(client, auth_headers, admin_org_id, db_session, plan):
    apply_plan(plan, db_session, admin_org_id)
    response = client.get("/transfers/", params={"page_size": 100}, headers=auth_headers)
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 931
    transfer_id = response.json()["items"][0]["transfer_id"]
    assert client.get(f"/transfers/{transfer_id}", headers=auth_headers).status_code == 200
    timeline = client.get(f"/case-timeline/{transfer_id}/timeline", headers=auth_headers)
    assert timeline.status_code == 200, timeline.text
    assert timeline.json()["provenance"]["source_type"] == "real_internal"


def test_cli_offline_run_writes_reports(tmp_path):
    assert cli(["--datasets", str(DATASETS), "--report-dir", str(tmp_path)]) == 0
    assert (tmp_path / "import_dry_run_report.md").exists()
    assert (tmp_path / "import_dry_run_report.json").exists()


def test_cli_refuses_to_commit_to_sqlite(tmp_path):
    with pytest.raises(SystemExit, match="Refusing to commit"):
        cli(["--datasets", str(DATASETS), "--database-url", f"sqlite:///{tmp_path / 'x.db'}", "--commit",
             "--report-dir", str(tmp_path)])


def test_cli_does_not_create_tables(tmp_path):
    from sqlalchemy import create_engine, inspect
    url = f"sqlite:///{tmp_path / 'empty.db'}"
    with pytest.raises(SystemExit, match="alembic upgrade head"):
        cli(["--datasets", str(DATASETS), "--database-url", url, "--report-dir", str(tmp_path)])
    engine = create_engine(url)
    assert inspect(engine).get_table_names() == []
    engine.dispose()
