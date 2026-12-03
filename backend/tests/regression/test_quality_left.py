"""Regression: the quality requirements left (SRS REL-6, REL-12, REL-13, REL-14, SEC-16, MAINT-3; DEC-153)."""
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import mailer, system_status

from .two_organizations import add_user, headers, login

ROOT = Path(__file__).resolve().parents[3]
CADDY = (ROOT / "deploy" / "Caddyfile").read_text(encoding="utf-8")
PROD = (ROOT / "docker-compose.prod.yml").read_text(encoding="utf-8")


def rule(text: str) -> dict[str, list[str]]:
    policy = re.search(r'Content-Security-Policy "([^"]*)"', text).group(1)
    return {part.split()[0]: part.split()[1:] for part in policy.split(";") if part.strip()}


def test_rel_12_an_administrator_sees_what_is_working_and_nobody_else_does(client, auth_headers, db_session, admin_org_id, monkeypatch):
    monkeypatch.setattr(mailer, "configured", lambda: False)
    said = client.get("/admin/system-status", headers=auth_headers).json()
    parts = {p["name"]: p for p in said["parts"]}
    assert list(parts) == ["Database", "Pregnancy model", "Embryo grader", "Literature model", "Image store", "Email"]
    assert parts["Database"]["state"] == "working" and parts["Email"]["state"] == "off"
    assert {p["state"] for p in said["parts"]} <= {"working", "off", "not installed", "not reachable", "not known"}
    assert said["working"] == sum(p["state"] == "working" for p in said["parts"]) and said["of"] == 6
    assert not re.search(r"postgresql|sqlite|password|[A-Z]:\\\\|/home/|127\.0\.0\.1|localhost", str(said))  # SEC-18
    add_user(db_session, admin_org_id, "status_vet", "veterinarian")
    assert client.get("/admin/system-status", headers=headers(login(client, "status_vet"))).status_code == 403


def test_rel_12_a_part_that_fails_says_so_and_stops_no_other(client, auth_headers, monkeypatch):
    def broken():
        raise RuntimeError("secret detail")
    monkeypatch.setattr(system_status, "_estimate", broken)
    parts = {p["name"]: p for p in client.get("/admin/system-status", headers=auth_headers).json()["parts"]}
    assert (parts["Pregnancy model"]["state"], "secret" in str(parts)) == ("not known", False) and parts["Database"]["state"] == "working"
    monkeypatch.setattr(system_status, "_estimate", lambda: {"state": "not installed", "detail": "No pregnancy model is installed"})
    assert client.get("/health/ml", headers=auth_headers).status_code == 503
    monkeypatch.setattr(system_status, "_estimate", lambda: {"state": "working", "detail": "v1"})
    assert client.get("/health/ml", headers=auth_headers).json()["prediction_model"] == "v1"  # it looked for a file no build writes


def test_rel_12_the_image_store_is_the_folder_grading_writes_to(client, auth_headers, monkeypatch, tmp_path):
    # Without OVULITE_UPLOADS_DIR the status read backend/uploads/ while graded images went to the repository's uploads/.
    from app.services import grading_record

    monkeypatch.delenv("OVULITE_UPLOADS_DIR", raising=False)
    monkeypatch.setattr(grading_record, "_REPOSITORY", tmp_path)

    def image_store():
        parts = client.get("/admin/system-status", headers=auth_headers).json()["parts"]
        return next(p["state"] for p in parts if p["name"] == "Image store")

    assert image_store() == "not reachable"
    (tmp_path / "uploads").mkdir()
    assert grading_record.uploads_dir() == tmp_path / "uploads" and image_store() == "working"


def test_rel_14_the_application_does_not_start_on_a_schema_it_does_not_expect(monkeypatch):
    bind = SimpleNamespace()
    newest = system_status.expected_schema()
    assert newest and (ROOT / "backend" / "alembic" / "versions" / f"{newest}.py").exists()
    for stored, starts in ((newest, True), ("001_initial", False), (None, True)):
        monkeypatch.setattr(system_status, "stored_schema", lambda _bind, at=stored: at)
        if starts:
            system_status.refuse_unexpected_schema(bind)
        else:
            with pytest.raises(system_status.UnexpectedSchema) as refused:
                system_status.refuse_unexpected_schema(bind)
            assert "Take a backup" in str(refused.value) and newest in str(refused.value)
    main = (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")
    assert main.index("system_status.refuse_unexpected_schema(engine)") < main.index('logger.info("Ovulite API started")')


def test_rel_13_rel_14_production_backs_up_daily_and_before_an_upgrade():
    script = (ROOT / "deploy" / "backup.sh").read_bytes()
    assert b"\r" not in script and script.startswith(b"#!/bin/sh")  # it runs in a Linux container
    text = script.decode()
    assert "sleep 86400" in text and "sha256sum" in text and ".part" in text  # daily, checkable, and never half a file
    assert re.search(r"backup-before-upgrade:\s+# SRS REL-14.*\n\s+condition: service_completed_successfully", PROD)
    assert '"once", "before-upgrade"' in PROD and '["sh", "/backup.sh", "daily"]' in PROD and re.search(r"^  backups:", PROD, re.M)
    assert "eol=lf" in (ROOT / ".gitattributes").read_text(encoding="utf-8")
    assert (ROOT / "scripts" / "restore_test.py").exists()


def test_sec_16_scripts_come_only_from_the_site_itself():
    for where, text in (("production", CADDY), ("the demo", (ROOT / "frontend" / "nginx.demo.conf").read_text(encoding="utf-8"))):
        policy = rule(text)
        assert policy["script-src"] == ["'self'", "https://accounts.google.com/gsi/client"], where
        assert policy["default-src"] == ["'self'"] and policy["object-src"] == ["'none'"] and policy["frame-ancestors"] == ["'none'"] and policy["base-uri"] == ["'self'"], where
        assert not any("*" in value for values in policy.values() for value in values), where
        # The fonts are in the app (26 November): no page asks another site for one, so the rule allows none.
        assert policy["font-src"] == ["'self'", "data:"], where
        assert not any("fonts." in value for value in policy["style-src"]), where
    sheets = [ROOT / "frontend" / "src" / "index.css", *sorted((ROOT / "frontend" / "src").rglob("*.tsx")), *sorted((ROOT / "frontend" / "src" / "assets" / "fonts").glob("*.css"))]
    assert not [s.name for s in sheets if re.search(r"https?://fonts\.g", s.read_text(encoding="utf-8"))]
    for sheet in (ROOT / "frontend" / "src" / "assets" / "fonts").glob("*.css"):
        files = re.findall(r"url\(\./([^)]+)\)", sheet.read_text(encoding="utf-8"))
        assert files and all((sheet.parent / f).read_bytes()[:4] == b"wOF2" for f in files), sheet.name
    assert "dockerfile: Dockerfile.demo" in PROD  # the built bundle: the development server needs inline scripts
    serve = (ROOT / "frontend" / "e2e" / "serve-dist.mjs").read_text(encoding="utf-8")
    assert '"deploy", "Caddyfile"' in serve and '"Content-Security-Policy": CSP' in serve  # the browser checks run under the same rule


def test_maint_3_new_versions_are_proposed_each_week():
    text = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert all(x in text for x in ("npm", "pip", "github-actions", "weekly"))
    assert "Keeping dependencies up to date" in (ROOT / "docs" / "DEVELOPING.md").read_text(encoding="utf-8")


def test_sec_9_a_production_server_is_opened_only_from_its_own_address(monkeypatch):
    from app.main import LOCAL_ORIGINS, allowed_origins

    monkeypatch.delenv("OVULITE_CORS_ORIGINS", raising=False)
    assert allowed_origins() == LOCAL_ORIGINS and "http://localhost:5174" in LOCAL_ORIGINS  # the demo
    monkeypatch.setenv("OVULITE_CORS_ORIGINS", "https://app.example.org/, https://two.example.org")
    assert "https://app.example.org" in allowed_origins() and "http://localhost:5174" in allowed_origins()
    monkeypatch.setenv("ENVIRONMENT", "production")
    assert allowed_origins() == ["https://app.example.org", "https://two.example.org"]
    assert "OVULITE_CORS_ORIGINS=https://${APP_DOMAIN" in PROD
