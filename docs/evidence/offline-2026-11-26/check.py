"""Run inside the scratch backend: is there really no internet, and does everything work without it?"""
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import date, timedelta

BASE = "http://127.0.0.1:8000"
TODAY = date.today()
day = lambda n: str(TODAY + timedelta(days=n))
number = int(time.time()) % 900000 + 8000000


def call(method, path, body=None, token=None, form=None, files=None, timeout=200):
    headers, data = {"X-Ovulite-Refresh-Token": "body"}, None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if form is not None:
        data, headers["Content-Type"] = urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded"
    elif files is not None:
        b = uuid.uuid4().hex
        name, raw = files
        data = (f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\nContent-Type: image/jpeg\r\n\r\n').encode() + raw + f"\r\n--{b}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={b}"
    elif body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if "json" in (r.headers.get("content-type") or "") else raw)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")[:300]


def say(ok, name, words=""):
    print(("WORKS  " if ok else "FAILS  ") + name + (f": {words}" if words else ""), flush=True)


reached = []
for host in (("1.1.1.1", 443), ("8.8.8.8", 53)):
    try:
        socket.create_connection(host, timeout=4).close()
        reached.append(host[0])
    except OSError:
        pass
try:
    socket.getaddrinfo("fonts.googleapis.com", 443)
    reached.append("dns")
except OSError:
    pass
print("INTERNET: " + ("REACHABLE " + str(reached) if reached else "none (checked: two addresses and a name)"), flush=True)
if reached:
    sys.exit("This is not an offline test.")

code, said = call("POST", "/auth/login", form={"username": "admin", "password": os.environ["OVULITE_INITIAL_ADMIN_PASSWORD"]})
say(code == 200, "Sign in", f"{code}")
T = said["access_token"]
home = lambda: call("GET", "/dashboard/pipeline", token=T)
code, kp0 = call("GET", "/dashboard/kpis", token=T)
say(code == 200, "Dashboard opens")


def total(path):
    c, j = call("GET", f"{path}?page_size=1", token=T)
    return j["total"] if c == 200 else None


opu0 = total("/opu-sessions/")
c, j = call("POST", "/donors/", {"tag_id": f"OFF-D-{number}"}, T)
donor = j["donor_id"]
c, j = call("POST", "/opu-sessions/", {"donor_id": donor, "opu_date": day(-1), "total_follicles": 20, "oocytes_recovered": 12}, T)
opu = j.get("opu_id") if isinstance(j, dict) else None
say(c == 201, "New OPU session saved", f"#{opu}")
say(total("/opu-sessions/") == opu0 + 1, "The list counts it", f"{opu0} before, {total('/opu-sessions/')} after")
c, f1 = call("GET", "/dashboard/funnel", token=T)
c2, kp1 = call("GET", "/dashboard/operations", token=T)
say(c == 200 and c2 == 200, "Dashboard figures after it")
found = [k for k in ("/dashboard/pipeline", "/dashboard/home") if call("GET", k, token=T)[0] == 200]
say(len(found) == 2, "Home and pipeline")
c, lab = call("GET", f"/lab/donors/{donor}/summary", token=T)
say(c == 200 and lab["opu_sessions"] == 1, "The donor's page shows it", f"{lab.get('opu_sessions') if isinstance(lab, dict) else c} session")
c, j = call("POST", "/recipients/", {"tag_id": f"OFF-R-{number}"}, T)
cow = j["recipient_id"]
c, j = call("POST", "/sires/", {"name": f"OFF Bull {number}"}, T)
sire = j["sire_id"]
c, j = call("POST", "/inseminations/", {"recipient_id": cow, "decision": "Inseminated", "insemination_date": day(-1), "sire_id": sire}, T)
say(c == 201, "Artificial insemination saved", f"{c}")
c, j = call("POST", "/transfers/", {"et_number": number, "et_date": day(-1), "recipient_id": call("POST", "/recipients/", {"tag_id": f"OFF-S-{number}"}, T)[1]["recipient_id"], "cl_measure_mm": "16.5", "cl_side": "Left"}, T)
say(c == 201, "Embryo transfer saved", f"ET {j.get('et_number') if isinstance(j, dict) else j}")
c, j = call("POST", "/predict/pregnancy", {"cl_measure_mm": 16.5, "embryo_stage": 7, "heat_day": 7, "fresh_or_frozen": "Fresh", "protocol_name": "CIDR"}, T)
say(c == 200, "Pregnancy estimate (AI)", f"{j['probability_percent']}%" if c == 200 else str(j))
raw = open("/offline/embryo.jpg", "rb").read()
c, j = call("POST", "/grade/embryo", token=T, files=("embryo.jpg", raw))
say(c == 200, "Embryo grading (AI)", f"{j['answer']}" if c == 200 else str(j))
c, j = call("GET", "/qc/summary", token=T)
say(c == 200, "Quality control (AI)", f"{c}")
for path, name in (("/analytics/kpis", "Analytics"), ("/vet/worklist", "Worklist"), ("/orders/", "Client orders"), ("/audit/events", "Audit trail"), ("/public/results", "Public results"), ("/review-flags/", "Review flags"), ("/embryos/bank/summary", "Frozen bank")):
    c, j = call("GET", path, token=T)
    say(c == 200, name, str(c))
c, j = call("GET", "/reports/export/transfers?format=pdf", token=T)
say(c == 200 and isinstance(j, bytes) and j[:4] == b"%PDF", "Report as PDF", f"{len(j)} bytes" if isinstance(j, bytes) else str(j)[:80])
started = time.time()
c, j = call("POST", "/literature/query", {"question": "Does the size of the corpus luteum affect pregnancy after embryo transfer?"}, T)
took = time.time() - started
text = json.dumps(j) if not isinstance(j, str) else j
answer = (j.get("answer") or "") if isinstance(j, dict) else ""
say(c == 200 and len(answer) > 40, "Literature (AI, Qwen)", f"{took:.0f} s, {len(j.get('citations', [])) if isinstance(j, dict) else 0} passages; {answer[:120]!r}; model: {(j.get('mode') or j.get('generation') or j.get('method')) if isinstance(j, dict) else text[:100]}")
