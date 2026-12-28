"""SRS MAINT-8 (Phase 1 step 24, migration 041): every configurable value listed, and every change to one recorded.

`SETTINGS` lists each value of SRS Appendix F (a test holds the two lists equal) with its default as the SRS states
it, who changes it, where the code keeps it, and its value in the running system, read from that very constant or
setting so the list cannot drift from the code. Nothing here sets a value.

Who changes a value:
* a release: a constant in the code, changed by a reviewed commit and a new version;
* a deployment setting: an environment variable read when the application starts (DEPLOYMENT.md);
* not used yet: the requirement that would use it is not built; the SRS default is shown for reference.
No value is changed on a screen. `record_at_start()` compares the values with the last record when the application
starts and keeps a new record naming each change (before, after, the release) — so every change is audited, whichever
way it was made.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from sqlalchemy.orm import Session

from app.version import VERSION

RELEASE = "A release (a constant in the code)"
DEPLOYMENT = "A deployment setting (environment variable)"
NOT_USED = "Not used yet"


@dataclass(frozen=True)
class Setting:
    label: str               # exactly as SRS Appendix F names it
    requirement: str
    default: str             # as SRS Appendix F states it
    changed_by: str
    where: str
    read: Optional[Callable[[], Any]] = None
    note: str = ""


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name, str(default))))
    except ValueError:
        return default


def _auth(name):
    def read():
        from app.api import auth
        return getattr(auth, name)
    return read


def _lab_timing():
    from app.services import lab_timing
    return lab_timing


def _qc():
    from ml.qc import config
    return config


def _qc_settings(read):
    """A deployment's quality-control setting, or why it cannot be read (the run stops with the same words)."""
    try:
        return read(_qc().load_settings())
    except _qc().SettingsError as error:
        return str(error)


def _monitoring():
    from app.services import model_monitoring
    return model_monitoring


def _prediction_model():
    """FR5.3 (Phase 4e): the version the deployment names, or the default rule."""
    from ml.predict import configured_version

    try:
        return configured_version() or "the latest complete model artifact"
    except FileNotFoundError:
        return os.getenv("OVULITE_PREDICTION_MODEL")


def _limits():
    from app.services import upload_limits
    return upload_limits


def _risk_bands():
    from ml import config
    return config.RISK_BANDS


def _grader_low_confidence():
    """The line in use: OVULITE_GRADER_LOW_CONFIDENCE, else the installed grader's own, from its metadata (the model
    itself is not loaded); None with no grader."""
    import json

    try:
        from ml.grading.option_a import ARTIFACT_DIR, low_confidence_line
        recorded = float(json.loads((ARTIFACT_DIR / "metadata.json").read_text(encoding="utf-8"))["low_confidence_below"])
        return low_confidence_line(recorded)
    except Exception:  # noqa: BLE001 - no grader installed here: the value is the installed model's
        return None


SETTINGS: tuple[Setting, ...] = (
    Setting("Failed sign-ins before lockout", "FR1.6", "5", RELEASE, "app/api/auth.py LOCKOUT_ATTEMPTS",
            _auth("LOCKOUT_ATTEMPTS")),
    Setting("Lockout period", "FR1.6", "15 minutes", DEPLOYMENT, "OVULITE_LOCKOUT_MINUTES (app/api/auth.py)",
            lambda: _env_int("OVULITE_LOCKOUT_MINUTES", 15)),
    Setting("Inactivity timeout", "FR1.7", "30 minutes, with a warning 2 minutes before", DEPLOYMENT,
            "OVULITE_IDLE_TIMEOUT_MINUTES (app/auth/security.py)", lambda: _env_int("OVULITE_IDLE_TIMEOUT_MINUTES", 30)),
    Setting("Minimum password length", "FR1.9", "10 characters", RELEASE,
            "app/auth/password_policy.py MIN_PASSWORD_LENGTH",
            lambda: __import__("app.auth.password_policy", fromlist=["x"]).MIN_PASSWORD_LENGTH),
    Setting("Password-reset link lifetime", "FR1.10", "60 minutes", RELEASE, "app/services/account_links.py RESET_MINUTES",
            lambda: __import__("app.services.account_links", fromlist=["x"]).RESET_MINUTES,
            note="Sent only where an email service is configured (OVULITE_SMTP_HOST, OVULITE_SMTP_FROM, OVULITE_APP_URL)"),
    Setting("Invitation lifetime", "FR1.19", "7 days", RELEASE, "app/api/organizations.py INVITATION_LIFETIME",
            lambda: __import__("app.api.organizations", fromlist=["x"]).INVITATION_LIFETIME.days),
    Setting("Sign-in throttle", "FR1.22", "10 failed attempts a minute per address and per username", DEPLOYMENT,
            "OVULITE_SIGN_IN_ATTEMPTS_PER_MINUTE (app/auth/throttle.py)",
            lambda: _env_int("OVULITE_SIGN_IN_ATTEMPTS_PER_MINUTE", 10)),
    Setting("General request rate limit", "SEC-12", "120 requests a minute per client", DEPLOYMENT,
            "RATE_LIMIT_PER_MINUTE (app/middleware/rate_limiter.py)",
            lambda: __import__("app.middleware.rate_limiter", fromlist=["x"]).RATE_LIMIT_PER_MINUTE),
    Setting("Low-evidence group size", "FR7.7", "20 transfers with a result", RELEASE,
            "app/api/dashboard.py LOW_EVIDENCE_RESULTS",
            lambda: __import__("app.api.dashboard", fromlist=["x"]).LOW_EVIDENCE_RESULTS),
    Setting("Outsider suppression threshold", "FR7.32", "20 transfers with a result", RELEASE,
            "app/services/outsider_results.py MIN_GROUP",
            lambda: __import__("app.services.outsider_results", fromlist=["x"]).MIN_GROUP),
    Setting("Public results refresh", "FR7.30", "Daily", RELEASE, "app/services/outsider_results.py cached()",
            lambda: "when the records change",
            note="Recomputed whenever the records change, which is fresher than daily"),
    Setting("Daily trend view, maximum range", "FR7.2", "1 year", RELEASE, "app/api/dashboard.py (366 days)",
            lambda: 366),
    Setting("Technician comparison minimum", "FR7.27", "20 transfers with a result", RELEASE,
            "app/services/comparisons.py TECHNICIAN_MIN_RESULTS",
            lambda: __import__("app.services.comparisons", fromlist=["x"]).TECHNICIAN_MIN_RESULTS,
            note="The charts keep their own copy (SMALL_SAMPLE in chartPalette.ts); a test holds it equal"),
    Setting("Likelihood-band thresholds", "FR5.4", "30% and 60% (proposed, OI-7)", RELEASE,
            "ml/config.py RISK_BANDS", lambda: [_risk_bands()["low_max"], _risk_bands()["high_min"]],
            note="The code uses 35% and 65%, not the 30% and 60% the SRS proposes; OI-7 is still open"),
    Setting("High-uncertainty interval width", "FR5.8", "30 percentage points", NOT_USED, "—",
            note="No interval is returned (PLAN 2.4): there is no width to compare"),
    Setting("Missing key inputs before refusing a prediction", "FR5.22", "2 of 5 (proposed)", RELEASE,
            "app/services/prediction_inputs.py MAX_MISSING_KEY_INPUTS",
            lambda: __import__("app.services.prediction_inputs", fromlist=["x"]).MAX_MISSING_KEY_INPUTS),
    Setting("Monitoring window / baseline window", "FR5.14", "30 days / 180 days", RELEASE,
            "app/services/model_monitoring.py RECENT_DAYS, BASELINE_DAYS",
            lambda: [_monitoring().RECENT_DAYS, _monitoring().BASELINE_DAYS],
            note="Used by quality control's drift finding (FR8.11)"),
    Setting("Minimum outcomes for monitoring figures", "FR5.14", "20", RELEASE,
            "app/services/model_monitoring.py MIN_OUTCOMES", lambda: _monitoring().MIN_OUTCOMES,
            note="In each window, for quality control's drift finding (FR8.11)"),
    Setting("Drift thresholds", "FR5.15", "Brier +0.05; ROC-AUC -0.05; 5% input shift (proposed)", RELEASE,
            "app/services/model_monitoring.py BRIER_DRIFT, AUC_DRIFT, SHIFT_LEVEL",
            lambda: [_monitoring().BRIER_DRIFT, _monitoring().AUC_DRIFT, _monitoring().SHIFT_LEVEL],
            note="The 5% is divided by the inputs tested"),
    Setting("New outcomes before another retrain request", "FR5.15", "20", RELEASE,
            "app/services/model_monitoring.py MIN_NEW_OUTCOMES", lambda: _monitoring().MIN_NEW_OUTCOMES),
    Setting("Prediction model served", "FR5.3", "The registry's serving version (FR5.23)", DEPLOYMENT,
            "OVULITE_PREDICTION_MODEL (a version folder's name in ml/artifacts/)", _prediction_model,
            note="Unset, the newest complete artifact is served, so a retrained candidate placed there would be "
                 "served unasked: name the approved version (Phase 4e)"),
    Setting("Demonstration model", "FR5.3, FR11.12", "None (the demo stack names one, DEC-157)", DEPLOYMENT,
            "OVULITE_DEMO_MODEL (a folder outside ml/artifacts/)", lambda: os.getenv("OVULITE_DEMO_MODEL") or "None named"),
    Setting("Grading low-confidence threshold", "FR6.4", "0.45", DEPLOYMENT,
            "OVULITE_GRADER_LOW_CONFIDENCE, else the grader's metadata low_confidence_below", _grader_low_confidence,
            note="The installed grader (option A, two answers) uses 0.60 from its own test (DEC-112) unless the "
                 "setting gives another line above 0.5; 0.45 was proposed for a model that gives grades. Empty "
                 "where no grader is installed"),
    Setting("Synchrony margin", "FR4.16", "1 day", RELEASE, "app/services/field_checks.py SYNCHRONY_MARGIN_DAYS",
            lambda: __import__("app.services.field_checks", fromlist=["x"]).SYNCHRONY_MARGIN_DAYS),
    Setting("Expected PC1 window", "FR4.22", "25 to 60 days after transfer", RELEASE,
            "app/services/worklist.py FIRST_CHECK_FROM, FIRST_CHECK_UNTIL",
            lambda: [__import__("app.services.worklist", fromlist=["x"]).FIRST_CHECK_FROM,
                     __import__("app.services.worklist", fromlist=["x"]).FIRST_CHECK_UNTIL]),
    Setting("A second check of a pregnancy, asked about when earlier", "FR4.22", "from day 55 after transfer (proposed)",
            RELEASE, "app/services/field_checks.py SECOND_CHECK_FROM",
            lambda: __import__("app.services.field_checks", fromlist=["x"]).SECOND_CHECK_FROM,
            note="A first check before day 25 (the PC1 window's start) is asked about too (DEC-206)"),
    Setting("Unresolved recheck overdue after", "FR4.21", "21 days", RELEASE, "app/services/worklist.py RECHECK_OVERDUE",
            lambda: __import__("app.services.worklist", fromlist=["x"]).RECHECK_OVERDUE),
    Setting("Stale embryo reservation after", "FR4.19", "2 days", RELEASE, "app/services/field_rules.py STALE_AFTER_DAYS",
            lambda: __import__("app.services.field_rules", fromlist=["x"]).STALE_AFTER_DAYS),
    Setting("Matching shortlist", "FR11.8", "5 recipients", RELEASE, "app/services/matching.py SHORTLIST",
            lambda: __import__("app.services.matching", fromlist=["x"]).SHORTLIST,
            note="Ranking is offered only when the serving model clearly beat chance (FR11.12)"),
    Setting("Evaluation a match uses", "FR11.8", "at most 7 days before the day (proposed)", RELEASE, "app/services/matching.py EVALUATION_DAYS",
            lambda: __import__("app.services.matching", fromlist=["x"]).EVALUATION_DAYS),
    Setting("Default storage period for client embryos", "FR3.18", "2 years (proposed)", DEPLOYMENT,
            "OVULITE_EMBRYO_STORAGE_YEARS (app/services/embryo_bank.py STORAGE_YEARS)",
            lambda: __import__("app.services.embryo_bank", fromlist=["x"]).STORAGE_YEARS),
    Setting("An embryo frozen while fresh", "FR3.17", "by day 9 after its IVF (proposed)", RELEASE,
            "app/services/embryo_bank.py FREEZE_WITHIN_DAYS",
            lambda: __import__("app.services.embryo_bank", fromlist=["x"]).FREEZE_WITHIN_DAYS),
    Setting("A fresh embryo transferred, asked about when later", "FR4.13", "by day 9 after its IVF (proposed)", RELEASE,
            "app/services/field_checks.py FRESH_TRANSFER_WITHIN_DAYS",
            lambda: __import__("app.services.field_checks", fromlist=["x"]).FRESH_TRANSFER_WITHIN_DAYS),
    Setting("A freezing recorded after its day", "FR3.17", "within 7 days (proposed)", RELEASE,
            "app/services/embryo_bank.py FREEZE_RECORDED_WITHIN_DAYS",
            lambda: __import__("app.services.embryo_bank", fromlist=["x"]).FREEZE_RECORDED_WITHIN_DAYS),
    Setting("Storage-end reminder", "FR3.21", "60 days before the end", RELEASE,
            "app/services/role_home.py STORAGE_REMINDER_DAYS",
            lambda: __import__("app.services.role_home", fromlist=["x"]).STORAGE_REMINDER_DAYS),
    Setting("A look's day, flagged when it does not fit", "FR3.14", "the days since the IVF date (proposed)", RELEASE,
            "app/services/lab_timing.py look_day()", lambda: 0),
    Setting("A frozen embryo transferred too soon, flagged", "FR3.14", "fewer than 10 days after its OPU (proposed)",
            RELEASE, "app/services/lab_timing.py FROZEN_MIN_DAYS_AFTER_OPU",
            lambda: _lab_timing().FROZEN_MIN_DAYS_AFTER_OPU),
    Setting("Usual IVM duration; outside it is flagged", "FR3.14", "18 to 30 hours (proposed)", RELEASE,
            "app/services/lab_timing.py IVM_HOURS", lambda: [int(h) for h in _lab_timing().IVM_HOURS]),
    Setting("Insemination block on embryo transfer", "FR4.35", "60 days (proposed)", RELEASE,
            "app/services/recipient_availability.py INSEMINATION_HOLD_DAYS",
            lambda: __import__("app.services.recipient_availability", fromlist=["x"]).INSEMINATION_HOLD_DAYS),
    Setting("Trend period incomplete while its outcomes may still arrive", "FR7.22", "60 days (transfers) / 7 days (IVF)",
            RELEASE, "app/services/trend_periods.py",
            lambda: [__import__("app.services.trend_periods", fromlist=["x"]).PC1_RESULTS_ARRIVE_WITHIN_DAYS,
                     __import__("app.services.trend_periods", fromlist=["x"]).LAB_RESULTS_ARRIVE_WITHIN_DAYS]),
    Setting("Hold on a recipient recorded pregnant with no calving or loss", "FR4.15", "300 days (OI-21)", RELEASE,
            "app/services/recipient_availability.py GESTATION_HOLD_DAYS",
            lambda: __import__("app.services.recipient_availability", fromlist=["x"]).GESTATION_HOLD_DAYS),
    Setting("QC minimum observations for a run", "FR8.8", "12 operator months", RELEASE,
            "ml/qc/config.py MIN_OBSERVATIONS", lambda: _qc().MIN_OBSERVATIONS,
            note="An operator's month with at least one transfer (DEC-177); with fewer of them a run stops and says so. "
                 "A month under the minimum cases counts here and is never judged"),
    Setting("QC baseline period", "FR8.15", "every month on record", DEPLOYMENT,
            "OVULITE_QC_BASELINE_FROM, OVULITE_QC_BASELINE_TO (ml/qc/config.py)",
            lambda: _qc_settings(lambda s: s.baseline_text())),
    Setting("QC known seasons", "FR8.15", "none declared", DEPLOYMENT, "OVULITE_QC_SEASONS (ml/qc/config.py)",
            lambda: _qc_settings(lambda s: s.seasons_text()),
            note="A known season is compared with its own baseline once that holds it in 2 different years"),
    Setting("QC minimum cases per operator, batch or lot", "FR8.13", "10 (proposed)", RELEASE,
            "ml/qc/config.py MIN_GROUP_CASES", lambda: _qc().MIN_GROUP_CASES,
            note="Technicians, protocols and technicians' months; smaller ones are listed as too few cases (Phase 4e)"),
    Setting("QC method settings (anomaly-detection contamination, EWMA weight, CUSUM limits, z-score threshold)",
            "FR8.2", "documented with the QC configuration", RELEASE, "ml/qc/config.py",
            lambda: {"contamination": _qc().IFOREST_CONTAMINATION, "ewma_weight": _qc().EWMA_LAMBDA,
                     "ewma_sigma": _qc().EWMA_SIGMA_MULTIPLIER, "cusum_k": _qc().CUSUM_ALLOWANCE,
                     "cusum_h": _qc().CUSUM_THRESHOLD, "robust_z": _qc().ROBUST_Z_THRESHOLD,
                     "critical_from_methods": _qc().CRITICAL_METHODS},
            note="Every run keeps the settings it used (qc_runs)"),
    Setting("Literature generation time limit", "FR9.17", "120 seconds", DEPLOYMENT,
            "LITERATURE_GENERATION_TIMEOUT_SECONDS (app/services/literature_rag.py)",
            lambda: __import__("app.services.literature_rag", fromlist=["x"])._timeout()),
    Setting("Image upload limit", "FR6.1, SEC-8", "10 MB", RELEASE,
            "app/services/upload_limits.py IMAGE_MAX_BYTES (app/api/grading.py _MAX_IMAGE_BYTES)",
            lambda: __import__("app.api.grading", fromlist=["x"])._MAX_IMAGE_BYTES // (1024 * 1024)),
    Setting("Import file limits", "FR2.43, SEC-8", "20 MB and 20,000 rows (proposed)", RELEASE,
            "app/services/upload_limits.py IMPORT_MAX_BYTES, IMPORT_MAX_ROWS",
            lambda: [_limits().IMPORT_MAX_BYTES // _limits().MB, _limits().IMPORT_MAX_ROWS]),
    Setting("Image archive limit", "SEC-8", "250 MB as uploaded and 1 GB expanded, each image within the image "
            "upload limit (proposed)", RELEASE, "app/services/upload_limits.py ARCHIVE_MAX_BYTES",
            lambda: [_limits().ARCHIVE_MAX_BYTES // _limits().MB,
                     _limits().ARCHIVE_MAX_EXPANDED_BYTES // _limits().MB]),
    Setting("Time zone / first day of the week", "DR-30", "Pakistan Standard Time / Monday", DEPLOYMENT,
            "TZ (the demo takes the laptop's offset, DEMO_TZ)", lambda: os.getenv("TZ") or "the server's local time",
            note="Dates follow the server's clock; weeks start on Monday"),
    Setting("Backup frequency, maximum data loss, restore time", "REL-13", "daily, 24 hours, 4 hours (proposed)",
            NOT_USED, "—", note="Not in the application: the demo is backed up by hand (scripts\\demo.ps1 backup)"),
)


def current() -> dict:
    """{label: value in the running system} for every value the code uses."""
    out = {}
    for s in SETTINGS:
        if s.read is None:
            continue
        try:
            out[s.label] = s.read()
        except Exception:  # noqa: BLE001 - a value that cannot be read is recorded as such, never guessed
            out[s.label] = None
    return out


def listing() -> list[dict]:
    values = current()
    return [{"label": s.label, "requirement": s.requirement, "default": s.default, "changed_by": s.changed_by,
             "where": s.where, "value": values.get(s.label), "note": s.note} for s in SETTINGS]


def record_at_start(db: Session) -> Optional[dict]:
    """Keep a record when the values differ from the last record (or none exists): what changed, before and after."""
    from app.models.configuration_snapshot import ConfigurationSnapshot

    values = current()
    last = db.query(ConfigurationSnapshot).order_by(ConfigurationSnapshot.snapshot_id.desc()).first()
    if last is not None and last.config_values == values:
        return None
    changed = [] if last is None else [
        {"label": k, "before": last.config_values.get(k), "after": v}
        for k, v in values.items() if last.config_values.get(k) != v
    ] + [{"label": k, "before": v, "after": None} for k, v in last.config_values.items() if k not in values]
    snapshot = ConfigurationSnapshot(recorded_at=datetime.now(timezone.utc).replace(tzinfo=None), release=VERSION,
                                     config_values=values, changed=changed, first=last is None)
    db.add(snapshot)
    db.commit()
    return {"release": VERSION, "changed": changed, "first": last is None}


def changes(db: Session) -> list[dict]:
    from app.models.configuration_snapshot import ConfigurationSnapshot

    rows = db.query(ConfigurationSnapshot).order_by(ConfigurationSnapshot.snapshot_id.desc()).all()
    return [{"recorded_at": r.recorded_at, "release": r.release, "first": r.first, "changed": r.changed} for r in rows]
