"""What is working just now, for administrators (SRS REL-12), and the schema this release expects (REL-14; DEC-153).

Each part says its state in words: working, not installed, not reachable, off. Nothing is guessed: a part that could not be asked says so,
and no answer holds a host, a path or a driver's text (SEC-18).
"""
import logging
import os
import urllib.request
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)
BACKEND = Path(__file__).resolve().parents[2]
PART_SECONDS = 4


class UnexpectedSchema(RuntimeError):
    """The database is not at the migration this release expects."""


def expected_schema() -> str | None:
    """The newest migration of this release; None where the migrations are not shipped with the code."""
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        config = Config()
        config.set_main_option("script_location", str(BACKEND / "alembic"))
        return ScriptDirectory.from_config(config).get_current_head()
    except Exception:
        logger.warning("The expected migration could not be read")
        return None


def stored_schema(bind) -> str | None:
    """The migration the database is at; None where Alembic does not manage it."""
    if not inspect(bind).has_table("alembic_version"):
        return None
    with bind.connect() as connection:
        return connection.execute(text("SELECT version_num FROM alembic_version")).scalar()


def refuse_unexpected_schema(bind) -> None:
    """SRS REL-14: the application does not run against a schema it does not expect."""
    stored, expected = stored_schema(bind), expected_schema()
    if stored is None or expected is None or stored == expected:
        return
    raise UnexpectedSchema(f"The database is at migration {stored}; this release expects {expected}. Take a backup, run 'alembic upgrade head' "
                           "with this release's code (or start the release that matches), and start again.")


def _literature() -> dict:
    from app.services.literature_rag import settings as literature_settings

    settings = literature_settings()
    if not settings["enabled"]:
        return {"state": "off", "detail": "The literature assistant's model is not switched on in this deployment"}
    try:
        with urllib.request.urlopen(settings["base_url"] + "/api/tags", timeout=PART_SECONDS):  # noqa: S310  the deployment's own address
            return {"state": "working", "detail": settings["model"]}
    except OSError:
        return {"state": "not reachable", "detail": f"{settings['model']} did not answer"}


def _estimate() -> dict:
    from app.services import demonstration
    from app.services.model_verdict import verdict

    shown = demonstration.model()
    if shown is not None:
        return {"state": "working", "detail": f"{shown.version}; a demonstration's, trained on sample data (DEC-157)"}
    try:
        from ml.predict import get_predictor

        model = get_predictor()
    except Exception:
        return {"state": "not installed", "detail": "No pregnancy model is installed"}
    judged = verdict(getattr(model, "metadata", None))
    return {"state": "working", "detail": f"{model.version}; " + ("experimental: no better than chance in its test" if judged["experimental"] else "beat chance in its test")}


def _grader() -> dict:
    try:
        from ml.grading.option_a import get_option_a_classifier

        return {"state": "working", "detail": get_option_a_classifier().version}
    except Exception:
        return {"state": "not installed", "detail": "No embryo grader is installed"}


def status(db: Session) -> dict:
    parts = []

    def part(name: str, what: str, ask):
        try:
            found = ask()
        except Exception:
            logger.exception("The status of %s could not be read", name)
            found = {"state": "not known", "detail": "It could not be asked"}
        parts.append({"name": name, "what": what, **found})

    def database():
        db.execute(text("SELECT 1"))
        return {"state": "working", "detail": f"migration {stored_schema(db.get_bind()) or 'not managed'}; this release expects {expected_schema() or 'not known'}"}

    def uploads():
        # The folder grading writes to, from the same function: this read backend/uploads/ while images went to the
        # repository's uploads/ when OVULITE_UPLOADS_DIR is not set (the development app, 3 December).
        from app.services.grading_record import uploads_dir

        folder = uploads_dir()
        return {"state": "working" if folder.is_dir() and os.access(folder, os.W_OK) else "not reachable", "detail": "where graded images are kept"}

    def email():
        from app.services import mailer

        return {"state": "working" if mailer.configured() else "off", "detail": "password-reset and confirmation links" if mailer.configured() else "No email service is configured"}

    part("Database", "every screen", database)
    part("Pregnancy model", "estimates and matching", _estimate)
    part("Embryo grader", "grading an image", _grader)
    part("Literature model", "answers with their papers", _literature)
    part("Image store", "graded images", uploads)
    part("Email", "links to people", email)
    return {"parts": parts, "working": sum(p["state"] == "working" for p in parts), "of": len(parts)}
