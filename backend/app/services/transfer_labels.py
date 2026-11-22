"""How a person refers to a transfer (moved from api/transfers.py, Phase 5b, MAINT-1)."""
from __future__ import annotations


def et_label(t) -> str:
    """How a person refers to a transfer: its register ET number, not transfer_id (the database key).

    The two differ for imported records (ET 278 is transfer_id 1209). Matches etLabel() in the frontend.
    """
    return f"ET {t.et_number}" if t.et_number is not None else f"Transfer record {t.transfer_id} (no ET number)"
