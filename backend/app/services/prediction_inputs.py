"""The pregnancy estimate's inputs: which were entered, which are key, and how to read them from a transfer.

SRS FR5.22: the result lists the inputs that were missing, and the estimate is refused when more than
MAX_MISSING_KEY_INPUTS of the key inputs are missing (SRS Appendix F, default 2 of CL size, embryo stage, fresh or
frozen, protocol and heat day), so a near-empty form never returns a confident-looking number.
SRS FR5.5, FR5.6: an estimate for a transfer is pre-filled from that transfer, its embryo and its recipient, and
carries the transfer's link.
"""
from typing import Optional

from sqlalchemy.orm import Session, joinedload

from app.models.embryo import Embryo
from app.models.et_transfer import ETTransfer

# Every model input, in the order the screen shows them, with the words used for it.
# The people's names for the model's inputs, shared with the model's own messages (ml/config.py, DEC-107 step 16).
from ml.config import INPUT_LABELS  # noqa: E402
KEY_INPUTS = ("cl_measure_mm", "embryo_stage", "fresh_or_frozen", "protocol_name", "heat_day")
MAX_MISSING_KEY_INPUTS = 2


def entered(value) -> bool:
    """A value the user gave. "Unknown" and blanks are what the model is given when nothing was entered."""
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip() not in ("", "Unknown")
    return True


def missing_inputs(features: dict) -> list[str]:
    """Labels of every model input not entered, key inputs first."""
    return [label for name, label in INPUT_LABELS.items() if not entered(features.get(name))]


def missing_key_inputs(features: dict) -> list[str]:
    return [INPUT_LABELS[name] for name in KEY_INPUTS if not entered(features.get(name))]


def refusal_for(features: dict) -> Optional[str]:
    """The reason to refuse an estimate with too few key inputs, or None."""
    missing = missing_key_inputs(features)
    if len(missing) <= MAX_MISSING_KEY_INPUTS:
        return None
    return (f"Too many key inputs are missing to estimate: {', '.join(missing)} ({len(missing)} of "
            f"{len(KEY_INPUTS)}; at most {MAX_MISSING_KEY_INPUTS} may be missing)")


def _number(value):
    return float(value) if value is not None else None


def inputs_from_transfer(db: Session, transfer_id: int, organization_id: int) -> Optional[tuple[ETTransfer, dict]]:
    """The estimate's inputs as the transfer, its embryo and its recipient record them (None: no such transfer)."""
    transfer = (
        db.query(ETTransfer)
        .options(joinedload(ETTransfer.embryo).joinedload(Embryo.donor), joinedload(ETTransfer.embryo).joinedload(Embryo.sire),
                 joinedload(ETTransfer.embryo).joinedload(Embryo.ivf_batch), joinedload(ETTransfer.protocol),
                 joinedload(ETTransfer.technician))
        .filter(ETTransfer.transfer_id == transfer_id, ETTransfer.organization_id == organization_id)
        .first()
    )
    if transfer is None:
        return None
    return transfer, _inputs(transfer, transfer.embryo, transfer.protocol.name if transfer.protocol else None,
                             transfer.technician.name if transfer.technician else None)


def inputs_from_form(db: Session, organization_id: int, form: dict) -> dict:
    """SRS FR5.6 (Phase 4e): the same inputs from a transfer being entered and not saved yet: what its form holds,
    with its chosen embryo, protocol and technician read from their records. Nothing is stored. A record that is not
    the organization's is a ValueError naming the field."""
    from types import SimpleNamespace

    from app.models.protocol import Protocol
    from app.models.technician import Technician

    def own(model, key, field):
        if form.get(field) is None:
            return None
        query = db.query(model).filter(key == form[field], model.organization_id == organization_id)
        if model is Embryo:
            query = query.options(joinedload(Embryo.donor), joinedload(Embryo.sire), joinedload(Embryo.ivf_batch))
        found = query.first()
        if found is None:
            raise ValueError(f"{field} does not identify a record in your organization")
        return found

    embryo = own(Embryo, Embryo.embryo_id, "embryo_id")
    protocol = own(Protocol, Protocol.protocol_id, "protocol_id")
    technician = own(Technician, Technician.technician_id, "technician_id")
    entered_transfer = SimpleNamespace(**{key: form.get(key) for key in ("cl_measure_mm", "heat_day", "bc_score",
                                                                         "cl_side", "et_date", "customer_id")})
    return _inputs(entered_transfer, embryo, protocol.name if protocol else None,
                   technician.name if technician else None)


def inputs_for_pair(embryo: Embryo, entered, protocol_name: Optional[str]) -> dict:
    """The same inputs for an embryo and a recipient it may go to (SRS FR11.8): `entered` holds what is recorded about her."""
    return _inputs(entered, embryo, protocol_name, None)


def _inputs(transfer, embryo, protocol_name: Optional[str], technician_name: Optional[str]) -> dict:
    """The model's inputs from a transfer (saved, or as its form holds it) and its embryo."""
    donor = embryo.donor if embryo else None
    sire = embryo.sire if embryo else None
    batch = embryo.ivf_batch if embryo else None
    days = (transfer.et_date - embryo.opu_date).days if embryo and embryo.opu_date and transfer.et_date else None
    inputs = {
        "cl_measure_mm": _number(transfer.cl_measure_mm),
        "embryo_stage": embryo.stage if embryo else None,
        "embryo_grade": embryo.grade if embryo else None,
        "heat_day": transfer.heat_day,
        "bc_score": _number(transfer.bc_score),
        "cl_side": transfer.cl_side,
        "protocol_name": protocol_name,
        "fresh_or_frozen": embryo.fresh_or_frozen if embryo else None,
        "technician_name": technician_name,
        "donor_breed": donor.breed if donor else None,
        "semen_type": (batch.semen_type if batch and batch.semen_type else (sire.semen_type if sire else None)),
        "donor_bw_epd": _number(donor.birth_weight_epd) if donor else None,
        "sire_bw_epd": _number(sire.birth_weight_epd) if sire else None,
        "days_opu_to_et": days,
        "customer_id": transfer.customer_id,
    }
    if inputs["semen_type"] == "Unknown":
        inputs["semen_type"] = None
    return inputs
