"""The pregnancy model's training rows from the database (SRS FR2.47, FR5.16; Phase 6, DEC-136).

Training read only `docs/dataset/ovulite_cleaned_et_data.csv`, a fixed export, so a record voided in the app could never
leave it. These rows come through the data layer, which leaves out every voided transfer, embryo and check
(`_hide_voided`), one organization's records only, transfers only (inseminations are never training data). Each row
carries what `ml/features.py training_labels()` needs to keep resolved outcomes only: the first and second check
results, lost to follow-up and the record type. `backend/scripts/export_training_set.py` writes them as a CSV that
`ml/run_training.py --csv` reads. A model trained from it is a candidate: installing one is the owner's (DEC-112).
"""
from __future__ import annotations

from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.models import Donor, Embryo, ETTransfer, Protocol, Sire, Technician

COLUMNS = ["et_number", "et_date", "customer_id", "farm_location", "cl_measure_mm", "cl_side", "bc_score", "heat_day",
           "protocol_name", "fresh_or_frozen", "technician_name", "embryo_stage", "embryo_grade", "opu_date",
           "donor_tag", "donor_breed", "donor_bw_epd", "sire_bw_epd", "semen_type", "pc1_result", "pc2_result",
           "follow_up_lost_on", "record_type"]


def _num(value):
    return None if value is None else float(value)


def training_rows(db: Session, organization_id: int) -> list[dict]:
    def own(model, key, value):
        return and_(key == value, model.organization_id == organization_id)

    rows = (db.query(ETTransfer, Embryo, Donor, Sire, Protocol, Technician)
            .outerjoin(Embryo, own(Embryo, Embryo.embryo_id, ETTransfer.embryo_id))
            .outerjoin(Donor, own(Donor, Donor.donor_id, Embryo.donor_id))
            .outerjoin(Sire, own(Sire, Sire.sire_id, Embryo.sire_id))
            .outerjoin(Protocol, own(Protocol, Protocol.protocol_id, ETTransfer.protocol_id))
            .outerjoin(Technician, own(Technician, Technician.technician_id, ETTransfer.technician_id))
            .filter(ETTransfer.organization_id == organization_id)
            .order_by(ETTransfer.et_date, ETTransfer.transfer_id).all())
    out = []
    for t, embryo, donor, sire, protocol, technician in rows:
        batch = embryo.ivf_batch if embryo is not None and embryo.ivf_batch is not None \
            and embryo.ivf_batch.organization_id == organization_id else None
        out.append({
            "et_number": t.et_number, "et_date": t.et_date, "customer_id": t.customer_id,
            "farm_location": t.farm_location, "cl_measure_mm": _num(t.cl_measure_mm), "cl_side": t.cl_side,
            "bc_score": _num(t.bc_score), "heat_day": t.heat_day,
            "protocol_name": protocol.name if protocol else None,
            "fresh_or_frozen": embryo.fresh_or_frozen if embryo else None,
            "technician_name": technician.name if technician else None,
            "embryo_stage": embryo.stage if embryo else None, "embryo_grade": embryo.grade if embryo else None,
            "opu_date": embryo.opu_date if embryo else None,
            "donor_tag": donor.tag_id if donor else None, "donor_breed": donor.breed if donor else None,
            "donor_bw_epd": _num(donor.birth_weight_epd) if donor else None,
            "sire_bw_epd": _num(sire.birth_weight_epd) if sire else None,
            "semen_type": (batch.semen_type if batch and batch.semen_type else (sire.semen_type if sire else None)),
            "pc1_result": t.pc1_result, "pc2_result": t.pc2_result,
            "follow_up_lost_on": t.follow_up_lost_on, "record_type": "transfer",
        })
    return out
