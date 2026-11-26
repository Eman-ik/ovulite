"""The application, run in this process against the QA copy, and the small records the cases start from."""
from __future__ import annotations

import itertools
import random
from datetime import date, timedelta

from tests.e2e.helpers import ADMIN_PASSWORD, MARKER, PASSWORD, STAFF, VIEWER

from .harness import case

TODAY = date.today()
_numbers = itertools.count(random.randint(7_000_000, 7_900_000))


def day(offset: int) -> str:
    return str(TODAY + timedelta(days=offset))


def number() -> int:
    return next(_numbers)


class Context:
    def __init__(self):
        from fastapi.testclient import TestClient

        from app.main import app
        self.app = app
        self.client = TestClient(app, raise_server_exceptions=False, client=("127.0.0.1", 50000))
        self.client.__enter__()
        self.heads: dict[str, dict] = {"nobody": {}}
        self.sign_in("admin", "admin", ADMIN_PASSWORD)
        found = self.call("admin", "GET", "/admin/users", params={"search": MARKER, "page_size": 100}).json()
        if not any(u["username"] == MARKER for u in found.get("items", [])):
            raise SystemExit("This is not the QA copy (no marker account). Nothing was written.")
        for role, username in STAFF.items():
            if not any(u["username"] == username for u in self.call("admin", "GET", "/admin/users", params={"search": username, "page_size": 100}).json()["items"]):
                self.call("admin", "POST", "/admin/users", json={"username": username, "password": PASSWORD, "role": role, "email": f"{username}@ovulite-qa.org", "full_name": username})
            self.sign_in(role, username, PASSWORD)
        if not any(u["username"] == VIEWER for u in self.call("admin", "GET", "/admin/users", params={"search": VIEWER, "page_size": 100}).json()["items"]):
            made = self.call("nobody", "POST", "/auth/register", json={"username": VIEWER, "password": PASSWORD, "email": "qa_viewer@ovulite-qa.org", "full_name": "QA Viewer", "signup_reason": "QA"})
            self.call("admin", "POST", f"/admin/users/{made.json()['user_id']}/approve")
        self.sign_in("viewer", VIEWER, PASSWORD)
        self.kept: dict = {}

    def sign_in(self, role, username, password):
        r = self.client.post("/auth/login", data={"username": username, "password": password}, headers={"X-Ovulite-Refresh-Token": "body"})
        assert r.status_code == 200, (username, r.status_code, r.text[:200])
        self.client.cookies.clear()
        self.heads[role] = {"Authorization": f"Bearer {r.json()['access_token']}"}
        return r.json()

    def call(self, role, method, path, headers=None, **kw):
        return self.client.request(method, path, headers={**self.heads[role], **(headers or {})}, **kw)

    def made(self, role, path, body, key, method="POST", **kw):
        r = self.call(role, method, path, json=body, **kw)
        assert r.status_code in (200, 201), (path, r.status_code, r.text[:260])
        return r.json()[key] if key else r.json()

    # ── the records a case starts from ──────────────────────────────────────
    def cow(self, **v):
        return self.made("veterinarian", "/recipients/", {"tag_id": f"TC-{number()}", **v}, "recipient_id")

    def donor(self, **v):
        return self.made("embryologist", "/donors/", {"tag_id": f"TD-{number()}", **v}, "donor_id")

    def sire(self, **v):
        return self.made("embryologist", "/sires/", {"name": f"Bull {number()}", **v}, "sire_id")

    def embryo(self, **v):
        return self.made("embryologist", "/embryos/", {"origin": "Brought in", "stage": 7, "grade": 1, "fresh_or_frozen": "Fresh", "status": "Transferable", **v}, "embryo_id")

    def opu(self, donor=None, recovered=12, offset=-10, **v):
        return self.made("embryologist", "/opu-sessions/", {"donor_id": donor or self.donor(), "opu_date": day(offset), "total_follicles": 20, "oocytes_recovered": recovered, **v}, "opu_id")

    def ivm(self, opu, put=10, mature=8, offset=-9, **v):
        return self.made("embryologist", f"/lab/opu-sessions/{opu}/ivm-batches", {"ivm_date": day(offset), "oocytes_in": put, "mature_oocytes_out": mature, "incubation_hours": 22, **v}, "ivm_batch_id")

    def ivf(self, opu=None, ivm=None, sire=None, offset=-8, **v):
        opu = opu or self.opu()
        ivm = ivm or self.ivm(opu)
        body = {"opu_id": opu, "ivm_batch_id": ivm, "sire_id": sire or self.sire(), "ivf_date": day(offset), "oocytes_used": 8, "cleaved_embryos": 6, "blastocysts": 3, **v}
        return self.made("embryologist", "/ivf-batches/", body, "ivf_batch_id")

    def transfer(self, cow=None, offset=-40, **v):
        return self.made("veterinarian", "/transfers/", {"et_number": number(), "et_date": day(offset), "recipient_id": cow or self.cow(), **v}, "transfer_id")

    def check(self, transfer, result="Pregnant", offset=-8, **v):
        return self.made("veterinarian", f"/vet/transfers/{transfer}/pregnancy-checks", {"check_date": day(offset), "result": result, "method": "Ultrasound", **v}, "check_id")

    def protocol(self, **v):
        return self.made("veterinarian", "/protocols/", {"name": f"Protocol {number()}", "protocol_type": "Synchronization", **v}, "protocol_id")

    def evaluation(self, cow, **v):
        return self.made("veterinarian", f"/vet/recipients/{cow}/evaluations", {"evaluation_date": day(-41), "eligibility": "Acceptable", "cl_present": True, "cl_side": "Left", "cl_diameter_mm": 17, "body_condition_score": 3.25, **v}, "evaluation_id")


def say(answer) -> str:
    """What an answer says, as a person would read it."""
    try:
        body = answer.json()
    except Exception:
        return f"{answer.status_code} {answer.headers.get('content-type', '')} {len(answer.content)} bytes"
    detail = body.get("detail") if isinstance(body, dict) else None
    if isinstance(detail, dict):
        detail = detail.get("message") or detail.get("code")
    if isinstance(detail, list):
        detail = "; ".join(f"{'.'.join(str(x) for x in e.get('loc', [])[1:])}: {e.get('msg')}" for e in detail)
    return f"{answer.status_code}" + (f": {detail}" if detail else "")


def http(kind, module, group, rule=""):
    """Adds one HTTP case: who asks what, and what must come back."""
    def add(title, given, expected, role, method, path, body=None, *, status, words="", check=None, show=None, params=None, rule=rule, **kw):
        def run(ctx):
            p = path(ctx) if callable(path) else path
            b = body(ctx) if callable(body) else body
            q = params(ctx) if callable(params) else params
            extra = {k: (v(ctx) if callable(v) else v) for k, v in kw.items()}
            r = ctx.call(role, method, p, **({"json": b} if b is not None else {}), **({"params": q} if q else {}), **extra)
            wanted = status if isinstance(status, tuple) else (status,)
            ok = r.status_code in wanted and words.lower() in r.text.lower()
            told = say(r)
            try:
                j = r.json()
            except Exception:
                j = r
            if ok and check is not None:
                ok = bool(check(j, ctx))
            if show is not None and r.status_code < 400:
                told = f"{r.status_code}: {show(j)}"
            return told, ok
        case(kind, module, group, title, given, expected, run, rule)
    return add


def flow(kind, module, group, rule=""):
    """Adds one case of several steps: a function of the context that returns (what came back, whether it is right)."""
    def add(title, given, expected, steps, rule=rule):
        case(kind, module, group, title, given, expected, steps, rule)
    return add
