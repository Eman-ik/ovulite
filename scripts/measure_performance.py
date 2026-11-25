"""Measure SRS PER-1 to PER-4 under the reference workload of PER-8 (Phase 2 step 33).

    backend/venv/Scripts/python.exe scripts/measure_performance.py --url http://127.0.0.1:8000 [--seconds 180]

Run against the QA app (scripts/start-qa-app.ps1, or a backend on the copy made by backend/tests/e2e/make_qa_db.py):
it writes estimates and grading results, and refuses any backend that is not on the QA copy (no marker account).

The workload (SRS PER-8, proposed): 30 staff signed in at once, each acting, waiting 2 to 6 seconds, and acting
again; 100 viewers, each reading their results page about once a minute; the public results page at 60 requests a
minute. Every simulated person comes from an address of their own (X-Forwarded-For, which the QA app believes from
this machine), as people on their own computers would, so the per-address limits apply to each as they would.

What each staff action is, by role (the roles' own screens and limits, DEC-82):
* an animal record opened (PER-1): a recipient, donor or sire, or a transfer or embryo record;
* a list or a dashboard read, most with a filter applied (PER-2): transfers by farm, recipients searched, the
  dashboard's figures, charts and trends for a farm or period, a role's home, the worklist;
* a pregnancy estimate for a recorded transfer (PER-3; veterinarians, embryologists, administrators);
* an image graded (PER-4; embryologists only), one of the 482 published blastocyst images.

Each request's time is from sending it to the last byte of the answer. A request that fails or is refused counts as
not completed in time. Results: the share completed within each requirement's limit (it must be 95% or more), with
the median, the 95th percentile and the slowest, and the computer it ran on.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import math
import os
import platform
import random
import statistics
import sys
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from tests.e2e.helpers import ADMIN_PASSWORD, MARKER, PASSWORD, STAFF, VIEWER  # noqa: E402

IMAGES = ROOT / "docs" / "Blastocystimages" / "Blastocyst images"
LIMITS = {"PER-1": 3.0, "PER-2": 4.0, "PER-3": 10.0, "PER-4": 15.0}
NAMES = {"PER-1": "Animal record opened", "PER-2": "List or dashboard, a filter applied",
         "PER-3": "Pregnancy estimate", "PER-4": "Image graded", "viewer": "Viewer's results page",
         "public": "Public results page"}


def hardware() -> dict:
    memory = None
    if os.name == "nt":
        class Status(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
        status = Status()
        status.dwLength = ctypes.sizeof(Status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            memory = round(status.ullTotalPhys / 2 ** 30, 1)
    cpu = platform.processor()
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    return {"cpu": cpu, "logical_cpus": os.cpu_count(), "memory_gb": memory, "os": platform.platform(),
            "python": platform.python_version()}


class Recorder:
    def __init__(self):
        self.lock = threading.Lock()
        self.rows: list[tuple[str, str, int, float]] = []
        self.errors: list[str] = []

    def timed(self, http: httpx.Client, category: str, label: str, method: str, path: str, **kwargs):
        start = time.perf_counter()
        try:
            response = http.request(method, path, **kwargs)
            status = response.status_code
        except httpx.HTTPError as error:  # no answer at all: counted as not in time, and named in the results
            response, status = None, 0
            with self.lock:
                self.errors.append(f"{label}: {type(error).__name__}")
        elapsed = time.perf_counter() - start
        with self.lock:
            self.rows.append((category, label, status, elapsed))
        return response


def address(n: int) -> str:
    return f"10.77.{n // 250}.{n % 250 + 1}"


def sign_in(base: str, username: str, password: str, n: int) -> dict:
    with httpx.Client(base_url=base, timeout=60) as http:
        response = http.post("/auth/login", data={"username": username, "password": password},
                             headers={"X-Forwarded-For": address(n)})
        response.raise_for_status()
        return {"Authorization": f"Bearer {response.json()['access_token']}"}


def prepare(base: str, admin: dict) -> dict:
    """Ids to open, filters to apply and estimate inputs, read once before the clock starts."""
    # Its own address: reading 60 transfers' estimate inputs is 60 requests to /predict, counted per address (SEC-12).
    with httpx.Client(base_url=base, timeout=120, headers={**admin, "X-Forwarded-For": address(2)}) as http:
        users = http.get("/admin/users", params={"search": MARKER, "page_size": 100}).json()
        if not any(u["username"] == MARKER for u in users.get("items", [])):
            raise SystemExit(f"The backend at {base} is not on the QA copy (no {MARKER} account). Nothing was written.")

        def ids(path, key, pages=3):
            found = []
            for page in range(1, pages + 1):
                items = http.get(path, params={"page": page, "page_size": 100}).json().get("items", [])
                found += [item[key] for item in items]
                if len(items) < 100:
                    break
            return found

        transfers = http.get("/transfers/", params={"page_size": 100}).json()["items"]
        farms = sorted({t["farm_location"] for t in transfers if t.get("farm_location")})
        inputs = []
        for t in random.sample(transfers, min(60, len(transfers))):
            answer = http.get(f"/predict/transfer-inputs/{t['transfer_id']}").json()
            values = {k: v for k, v in (answer.get("inputs") or {}).items() if v is not None}
            # The estimate needs a CL size and an embryo stage (and refuses more than 2 of its 5 key inputs missing).
            if not answer.get("refusal") and len(answer.get("missing_key_inputs", [])) <= 2 \
                    and "cl_measure_mm" in values and "embryo_stage" in values:
                inputs.append({**values, "transfer_id": t["transfer_id"]})
        data = {"recipients": ids("/recipients/", "recipient_id"), "donors": ids("/donors/", "donor_id"),
                "sires": ids("/sires/", "sire_id"), "transfers": [t["transfer_id"] for t in transfers],
                "embryos": ids("/embryos/", "embryo_id"), "farms": farms or [None], "estimates": inputs,
                "images": sorted(IMAGES.glob("*.jpg"))}
    if not data["images"]:
        raise SystemExit(f"No blastocyst images in {IMAGES} (docs/RUNNING.md §9 unpacks them).")
    if not data["estimates"]:
        raise SystemExit("No recorded transfer has the inputs an estimate needs.")
    return data


def staff_action(rec: Recorder, http: httpx.Client, role: str, data: dict):
    today = date.today()
    farm = random.choice(data["farms"])
    period = {"date_from": (today - timedelta(days=random.choice((90, 180, 365)))).isoformat(),
              "date_to": today.isoformat()}
    roll = random.random()
    heavy = {"veterinarian": ("PER-3",), "embryologist": ("PER-3", "PER-4"), "admin": ("PER-3",)}.get(role, ())
    if role == "researcher":  # reads analyses and no record (DEC-146): records answered 403 and were counted as failures
        label, path, params = random.choice([
            ("GET /dashboard/home", "/dashboard/home", {}), ("GET /dashboard/kpis for a period", "/dashboard/kpis", period),
            ("GET /dashboard/charts for a period", "/dashboard/charts", period),
            ("GET /analytics/groups", "/analytics/groups", {}), ("GET /analytics/laboratory", "/analytics/laboratory", {})])
        rec.timed(http, "PER-2", label, "GET", path, params=params)
        return
    if heavy and roll < 0.12:
        kind = random.choice(heavy)
        if kind == "PER-3":
            rec.timed(http, "PER-3", "POST /predict/pregnancy", "POST", "/predict/pregnancy",
                      json=random.choice(data["estimates"]))
        else:
            image = random.choice(data["images"])
            rec.timed(http, "PER-4", "POST /grade/embryo", "POST", "/grade/embryo",
                      files={"image": (image.name, image.read_bytes(), "image/jpeg")})
    elif roll < 0.55:
        kind, key = random.choice((("recipients", "recipients"), ("donors", "donors"), ("sires", "sires"),
                                   ("transfers", "transfers"), ("embryos", "embryos")))
        record = random.choice(data[key])
        rec.timed(http, "PER-1", f"GET /{kind}/{{id}}", "GET", f"/{kind}/{record}")
    else:
        reads = [("GET /transfers/ searched for a farm", "/transfers/", {"search": farm, "page_size": 25}),
                 ("GET /transfers/ by first-check result", "/transfers/",
                  {"pc1_result": random.choice(("Pregnant", "Open")), "page_size": 25}),
                 ("GET /recipients/ searched", "/recipients/", {"search": str(random.randint(1, 99)), "page_size": 25}),
                 ("GET /dashboard/home", "/dashboard/home", {}),
                 ("GET /vet/worklist", "/vet/worklist", {})]
        if role == "admin":
            reads += [("GET /dashboard/kpis for a farm and period", "/dashboard/kpis", {**period, "farm_location": farm}),
                      ("GET /dashboard/charts for a period", "/dashboard/charts", period),
                      ("GET /dashboard/trends for a period", "/dashboard/trends",
                       {**period, "metric": random.choice(("pregnancy_rate", "cleavage_rate", "blastocyst_rate"))})]
        label, path, params = random.choice(reads)
        rec.timed(http, "PER-2", label, "GET", path, params={k: v for k, v in params.items() if v is not None})


def run(base: str, seconds: float, staff: int, viewers: int, public_per_minute: int) -> dict:
    admin = sign_in(base, "admin", ADMIN_PASSWORD, 0)
    data = prepare(base, admin)
    roles = (["embryologist"] * 10 + ["veterinarian"] * 10 + ["researcher"] * 5 + ["admin"] * 5)[:staff]
    accounts = {"admin": ("admin", ADMIN_PASSWORD), **{r: (u, PASSWORD) for r, u in STAFF.items()}}
    tokens = {role: sign_in(base, *accounts[role], 1 + i) for i, role in enumerate(sorted(set(roles)))}
    viewer = sign_in(base, VIEWER, PASSWORD, 9)
    rec, stop = Recorder(), time.monotonic() + seconds

    def staff_loop(n: int, role: str):
        # A connection idle longer than the server keeps one (5 s) is opened again, as a browser does.
        with httpx.Client(base_url=base, timeout=120, limits=httpx.Limits(keepalive_expiry=3),
                          headers={**tokens[role], "X-Forwarded-For": address(100 + n)}) as http:
            time.sleep(random.uniform(0, 3))
            while time.monotonic() < stop:
                staff_action(rec, http, role, data)
                time.sleep(random.uniform(2, 6))

    def paced(category: str, path: str, per_minute: float, headers: dict, people: int):
        with httpx.Client(base_url=base, timeout=60) as http:
            n = 0
            while time.monotonic() < stop:
                rec.timed(http, category, f"GET {path}", "GET", path,
                          headers={**headers, "X-Forwarded-For": address(400 + n % people)})
                n += 1
                time.sleep(60.0 / per_minute)

    threads = [threading.Thread(target=staff_loop, args=(n, role)) for n, role in enumerate(roles)]
    threads.append(threading.Thread(target=paced, args=("viewer", "/viewer/results", viewers, viewer, viewers)))
    threads.append(threading.Thread(target=paced, args=("public", "/public/results", public_per_minute, {}, 250)))
    started = datetime.now().astimezone()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    result = summarise(rec.rows, started, seconds, staff, viewers, public_per_minute)
    result["no_answer"] = rec.errors
    return result


def percentile(values: list[float], share: float) -> float:
    """The nearest-rank percentile: the smallest value with at least `share` of the values at or below it. (A first
    version rounded 95.5 to 96, Python rounding halves to even, and reported the 96th of 100; its test caught it.)"""
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, math.ceil(share * len(ordered)) - 1))]


def summarise(rows, started, seconds, staff, viewers, public_per_minute) -> dict:
    result = {"started": started.isoformat(timespec="seconds"), "seconds": seconds, "hardware": hardware(),
              "workload": {"staff": staff, "viewers": viewers, "public_per_minute": public_per_minute,
                           "staff_wait_seconds": [2, 6]}, "categories": {}}
    for category in ("PER-1", "PER-2", "PER-3", "PER-4", "viewer", "public"):
        mine = [r for r in rows if r[0] == category]
        if not mine:
            continue
        times = [r[3] for r in mine]
        ok = [r for r in mine if 200 <= r[2] < 300]
        limit = LIMITS.get(category)
        within = sum(1 for r in ok if limit is None or r[3] <= limit)
        statuses: dict[str, int] = {}
        for r in mine:
            statuses[str(r[2])] = statuses.get(str(r[2]), 0) + 1
        result["categories"][category] = {
            "name": NAMES[category], "n": len(mine), "failed": len(mine) - len(ok), "statuses": statuses,
            "limit_s": limit, "within_limit": within, "share_within": round(within / len(mine), 4),
            "median_s": round(statistics.median(times), 3), "p95_s": round(percentile(times, 0.95), 3),
            "max_s": round(max(times), 3), "meets": None if limit is None else within / len(mine) >= 0.95,
            "operations": sorted({r[1] for r in mine})}
    # Every request, so any figure above can be computed again from the evidence.
    result["requests"] = [{"category": c, "operation": op, "status": s, "seconds": round(t, 4)} for c, op, s, t in rows]
    return result


def markdown(result: dict) -> str:
    h = result["hardware"]
    lines = [f"Run {result['started']}, {result['seconds']:.0f} s; {result['workload']['staff']} staff, "
             f"{result['workload']['viewers']} viewers, public page {result['workload']['public_per_minute']}/min. "
             f"Computer: {h['cpu']}, {h['logical_cpus']} logical CPUs, {h['memory_gb']} GB, {h['os']}.", "",
             "| Requirement | Requests | Failed | Within the limit | Median | 95th percentile | Slowest | Limit | Met |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for category, c in result["categories"].items():
        limit = f"{c['limit_s']:.0f} s" if c["limit_s"] else "—"
        met = "—" if c["meets"] is None else ("yes" if c["meets"] else "**no**")
        lines.append(f"| {category if category.startswith('PER') else ''} {c['name']} | {c['n']} | {c['failed']} | "
                     f"{100 * c['share_within']:.1f}% | {c['median_s']:.2f} s | {c['p95_s']:.2f} s | {c['max_s']:.2f} s | "
                     f"{limit} | {met} |")
    if result.get("no_answer"):
        lines += ["", "Requests with no answer at all (counted as not in time): " + "; ".join(result["no_answer"])]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--seconds", type=float, default=180)
    parser.add_argument("--staff", type=int, default=30)
    parser.add_argument("--viewers", type=int, default=100)
    parser.add_argument("--public-per-minute", type=int, default=60)
    parser.add_argument("--out", type=Path, default=ROOT / ".work" / f"performance-{date.today().isoformat()}.json")
    args = parser.parse_args()
    result = run(args.url.rstrip("/"), args.seconds, args.staff, args.viewers, args.public_per_minute)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(markdown(result))
    print(f"\nEvery request: {args.out}")


if __name__ == "__main__":
    main()
