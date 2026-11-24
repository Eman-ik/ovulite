"""The pregnancy rate the model was trained on beside the programme's since (SRS FR5.24; Phase 7g, DEC-145).

The programme's rate is the first-check rate of the transfers made after the training data ended, so the two are not the
same records counted twice. They differ clearly when the 95% interval of the difference leaves out zero; then the model
should be recalibrated before more of its estimates are trusted, and every estimate says so.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from sqlalchemy.orm import Session

from app.models.et_transfer import ETTransfer
from app.services import outcome_counts

MIN_RESULTS = 20  # below it the programme's rate is not compared (FR7.7's low evidence)


def _training(metadata: Optional[dict]) -> Optional[dict]:
    train = ((metadata or {}).get("split") or {}).get("train") or {}
    n, rate, period = train.get("n_samples"), train.get("pregnancy_rate"), str(train.get("date_range") or "")
    try:
        ended = date.fromisoformat(period.split(" to ")[1].strip())
    except (IndexError, ValueError):
        return None
    if not n or rate is None:
        return None
    return {"n": int(n), "rate": float(rate), "ended": ended, "period": period}


def compare(db: Session, organization_id: int, metadata: Optional[dict]) -> dict:
    """{"training_rate", "training_n", "programme_rate", "programme_n", "since", "differs", "statement"}; a part that is not
    recorded is null, with the sentence saying so."""
    trained = _training(metadata)
    if trained is None:
        return {"training_rate": None, "training_n": None, "training_period": None, "programme_rate": None, "programme_n": 0,
                "since": None, "differs": None,
                "statement": "The pregnancy rate this model was trained on is not recorded with it."}
    counts = outcome_counts.first_check(db.query(ETTransfer).filter(
        ETTransfer.organization_id == organization_id, ETTransfer.et_date > trained["ended"]).all())
    n, k = counts["with_result"], counts["pregnant"]
    out = {"training_rate": round(trained["rate"], 4), "training_n": trained["n"], "training_period": trained["period"],
           "programme_rate": counts["rate"], "programme_n": n, "since": trained["ended"].isoformat(), "differs": None}
    base = f"Trained on {trained['n']} transfers of which {trained['rate']:.1%} were pregnant ({trained['period']})"
    if n < MIN_RESULTS:
        return {**out, "statement": f"{base}. {n} of the programme's transfers since have a first-check result; {MIN_RESULTS} "
                                    "are needed to compare the two."}
    rate = k / n
    half = 1.96 * (trained["rate"] * (1 - trained["rate"]) / trained["n"] + rate * (1 - rate) / n) ** 0.5
    differs = abs(rate - trained["rate"]) > half
    statement = f"{base}; since then {rate:.1%} of the programme's {n} transfers with a result were pregnant."
    if differs:
        way = "higher" if rate > trained["rate"] else "lower"
        statement += (f" That is clearly {way} (by {abs(rate - trained['rate']) * 100:.1f} points, 95% interval "
                      f"{(abs(rate - trained['rate']) - half) * 100:.1f} to {(abs(rate - trained['rate']) + half) * 100:.1f}): the "
                      "model should be recalibrated before more of its estimates are trusted.")
    else:
        statement += " No clear difference."
    return {**out, "differs": differs, "statement": statement}


def current(db: Session, organization_id: int) -> Optional[dict]:
    """The same for the model that is served; None when no model is installed here."""
    try:
        from ml.predict import get_predictor
        metadata = get_predictor().metadata
    except Exception:  # noqa: BLE001 - no model here
        return None
    return compare(db, organization_id, metadata)
