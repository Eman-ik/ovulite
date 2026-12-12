"""How a person refers to a transfer (moved from api/transfers.py, Phase 5b, MAINT-1)."""
from __future__ import annotations


def et_label(t) -> str:
    """How a person refers to a transfer: its register ET number, not transfer_id (the database key).

    The two differ for imported records (ET 278 is transfer_id 1209). Matches etLabel() in the frontend.
    """
    return f"ET {t.et_number}" if t.et_number is not None else f"Transfer record {t.transfer_id} (no ET number)"


FAILED = "Failed"  # follow_up_lost_reason of a transfer whose embryo was not deposited (DEC-186, migration 068)
FAILED_TEXT = "Transfer failed: embryo not deposited"


def failed(t) -> bool:
    """The embryo was not deposited, or was lost during the transfer (the review's N6, DEC-186)."""
    return getattr(t, "follow_up_lost_reason", None) == FAILED


def lost_text(t) -> str | None:
    """A transfer that takes no check, worded: failed, or lost to follow-up with its reason; None when neither."""
    if getattr(t, "follow_up_lost_on", None) is None:
        return None
    return FAILED_TEXT if failed(t) else f"Lost to follow-up ({t.follow_up_lost_reason})"
