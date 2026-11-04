"""Helpers shared by the live end-to-end checks."""
import os
import uuid

import httpx
import pytest

BASE = os.environ.get("OVULITE_E2E_URL")
ADMIN_PASSWORD = os.environ.get("OVULITE_E2E_ADMIN_PASSWORD", "ovulite2026")
PASSWORD = "QaStrongPass2026!"
MARKER = "qa_e2e_marker"
STAFF = {"embryologist": "qa_lab", "veterinarian": "qa_vet", "researcher": "qa_research"}
VIEWER = "qa_viewer"


def known_gap(requirement: str, plan_step: str):
    """A check of something the SRS requires but the code does not do yet.

    strict=True: the day the code is fixed the check passes, the run reports XPASS as a failure, and the marker must be
    removed. A known gap can therefore never stay listed after it is closed.
    """
    return pytest.mark.xfail(strict=True, reason=f"{requirement} is not built yet; PLAN step {plan_step}")


def unique(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def login(client: httpx.Client, username: str, password: str = PASSWORD) -> httpx.Response:
    return client.post("/auth/login", data={"username": username, "password": password})


def bearer(response: httpx.Response) -> dict:
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
