"""SRS FR7.26 (the Must gaps, step 18, migration 037): synthetic data never reaches the records, so no screen that
reads them can show it; the import's staging, where it stays, says so on the page.

Committing a synthetic batch already inserted nothing (tests/integration/test_release60_workflows.py); the database now
refuses a transfer's provenance or case metadata that says ``synthetic_demo``, whatever writes it.
"""
import uuid
from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.case_metadata import CaseMetadata
from app.models.et_transfer import ETTransfer
from app.models.intake_batch import IntakeBatch, TransferProvenance
from tests.et_numbers import next_et_number


@pytest.fixture
def transfer_and_batch(db_session, admin_org_id):
    transfer = ETTransfer(organization_id=admin_org_id, et_number=next_et_number(), et_date=date(2026, 3, 2))
    batch = IntakeBatch(organization_id=admin_org_id, batch_id=str(uuid.uuid4()), filename="demo.csv", raw_csv="x",
                        checksum=uuid.uuid4().hex, source_type="synthetic_demo", source_reference="fixture",
                        mapping={}, report={}, created_by="test")
    db_session.add_all([transfer, batch])
    db_session.flush()
    return transfer, batch


def _refused(db_session, row):
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(row)
            db_session.flush()


def test_fr7_26_a_transfer_cannot_come_from_synthetic_data(db_session, admin_org_id, transfer_and_batch):
    transfer, batch = transfer_and_batch
    _refused(db_session, TransferProvenance(organization_id=admin_org_id, transfer_id=transfer.transfer_id,
                                            batch_id=batch.batch_id, source_row=2, source_type="synthetic_demo"))
    _refused(db_session, CaseMetadata(organization_id=admin_org_id, transfer_id=transfer.transfer_id, data={},
                                      source_type="synthetic_demo", source_reference="fixture", updated_by="test"))


def test_fr7_26_real_sources_are_kept(db_session, admin_org_id, transfer_and_batch):
    transfer, batch = transfer_and_batch
    db_session.add_all([
        TransferProvenance(organization_id=admin_org_id, transfer_id=transfer.transfer_id, batch_id=batch.batch_id,
                           source_row=2, source_type="real_internal"),
        CaseMetadata(organization_id=admin_org_id, transfer_id=transfer.transfer_id, data={},
                     source_type="public_dataset", source_reference="fixture", updated_by="test"),
    ])
    db_session.flush()
    assert db_session.query(TransferProvenance).filter_by(transfer_id=transfer.transfer_id).count() == 1
