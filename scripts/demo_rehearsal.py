"""The demo rehearsed through the API, in the order of docs/DEMO_SCRIPT.md (demo critical path step 17, DEC-107).

    scripts\\demo.ps1 backup                       # first: the rehearsal writes records
    backend\\venv\\Scripts\\python.exe scripts/demo_rehearsal.py
    scripts\\demo.ps1 restore -From backups\\demo\\<time>

Runs against the demo stack only (http://127.0.0.1:8000 with the logins in .env.demo, which it reads and never prints;
the development app's passwords are not those, so it stops at the first sign-in there). As each role it does what the
demo shows: the outsider's results and question, the administrator's home and a client's report (kept on the
client's history) and a file imported twice, the laboratory recording fresh embryos (once, though sent twice) and
grading an image, the veterinarian's transfer, estimate and check and a recipient sold, the researcher's analytics and
a literature question answered by the local model (Phase 3b added the four of Phase 1 and 2). Every step says pass or FAIL; the exit
code is the number of failures. Its recipient and lab records are marked REHEARSAL-<n>, and its ET numbers are 900000
and up, so a missed restore can be found.
"""
from __future__ import annotations

import base64
import json
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "http://127.0.0.1:8000"
IMAGE = ROOT / "docs" / "Blastocystimages" / "Blastocyst images" / "blq3.jpg"
ENV_FILE = ROOT / ".env.demo"

results: list[tuple[str, str, bool, str]] = []
role = "setup"
last_headers: dict[str, str] = {}  # the latest answer's headers (Idempotent-Replayed, REL-9)


def check(step: str, ok: bool, detail: str = "") -> bool:
    results.append((role, step, bool(ok), detail))
    print(f"{'pass' if ok else 'FAIL'}  [{role}] {step}" + (f"  ({detail})" if detail and not ok else ""))
    return bool(ok)


def call(method: str, path: str, body=None, token: str | None = None, form: bool = False, raw: bytes | None = None,
         content_type: str | None = None, timeout: int = 60, extra: dict | None = None):
    global last_headers
    headers = {"X-Ovulite-Refresh-Token": "body", "X-Ovulite-Request": "1", **(extra or {})}
    data = raw
    if body is not None:
        data = urllib.parse.urlencode(body).encode() if form else json.dumps(body).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
    if content_type:
        headers["Content-Type"] = content_type
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
            last_headers = {k.lower(): v for k, v in response.headers.items()}
            return response.status, (json.loads(payload) if payload else None)
    except urllib.error.HTTPError as error:
        last_headers = {k.lower(): v for k, v in error.headers.items()}
        payload = error.read()
        try:
            return error.code, json.loads(payload)
        except ValueError:
            return error.code, payload.decode("utf-8", "replace")[:300]


def sign_in(username: str, password: str) -> str | None:
    status, answer = call("POST", "/auth/login", {"username": username, "password": password}, form=True)
    check(f"{username} signs in", status == 200 and isinstance(answer, dict) and "access_token" in answer, f"{status}")
    return answer.get("access_token") if status == 200 else None


def multipart(field: str, filename: str, content: bytes, mime: str) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {mime}\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def main() -> int:
    global role
    if not ENV_FILE.exists():
        print("No .env.demo: start the demo stack first (scripts\\demo.ps1 start).")
        return 1
    env = dict(line.split("=", 1) for line in ENV_FILE.read_text().splitlines() if "=" in line and not line.startswith("#"))
    staff, admin_password = env["DEMO_STAFF_PASSWORD"].strip(), env["DEMO_ADMIN_PASSWORD"].strip()
    today = date.today().isoformat()
    tag = f"REHEARSAL-{random.randint(100000, 999999)}"

    status, health = call("GET", "/health")
    if not check("the demo backend answers", status == 200, f"{status}"):
        return 1
    print(f"      version {health.get('version')}")

    # ── Signed out: the programme's results (FR7.30) ───────────────────────────────────────────────────────────────
    role = "public"
    status, public = call("GET", "/public/results")
    check("the results page's figures come from the records", status == 200 and public.get("transfers_total", 0) > 900,
          f"{status} {str(public)[:120]}")
    if status == 200:
        first = public["first_check"]
        print(f"      {public['transfers_total']} transfers, {public['farms_served']} farms, first check "
              f"{first.get('rate_pct')}% ({first.get('pregnant')} of {first.get('with_result')})")

    # ── A visitor: no account, a question (DEC-150) ────────────────────────────────────────────────────────────────
    role = "visitor"
    check("sign-up is closed", (call("GET", "/public/options")[1] or {}).get("signup") is False)
    check("is refused the records", call("GET", "/transfers/")[0] == 401)
    asked = f"{tag}: how many heifers can you take?"
    status, answer = call("POST", "/public/inquiries", {"name": "Rehearsal Visitor", "email": "rehearsal@example.com",
                                                        "phone": "0300-1234567", "message": asked, "farm": "Rehearsal Farm"})
    check("asks a question with no account", status == 201, f"{status} {str(answer)[:120]}")

    # ── The administrator: home, users, a client's report (FR10.14) ────────────────────────────────────────────────
    role = "admin"
    admin = sign_in("admin", admin_password)
    if admin:
        status, home = call("GET", "/dashboard/home", token=admin)
        check("opens the programme's home", status == 200 and bool(home.get("items")), f"{status}")
        status, questions = call("GET", "/consultations/inquiries", token=admin)
        check("reads the visitor's question", status == 200 and any(q["message"] == asked for q in questions), f"{status}")
        check("lists the accounts", call("GET", "/admin/users?page_size=100", token=admin)[0] == 200)
        status, orders = call("GET", "/orders/?page_size=100", token=admin)
        order = (orders.get("items") or [None])[0] if status == 200 else None
        check("lists the client orders", order is not None, f"{status}")
        if order:
            status, report = call("GET", f"/reports/order/{order['order_id']}?format=pdf&delivery=json", token=admin)
            pdf = base64.b64decode(report.get("content_base64", "")) if status == 200 else b""
            check("produces an order's client report as a PDF", pdf.startswith(b"%PDF"), f"{status}, {len(pdf)} bytes")
            # Phase 3b: the client's history keeps every report as it was produced (FR10.15, Phase 1 step 23).
            status, history = call("GET", f"/reports/client/{order['client_id']}/history", token=admin)
            kept = [r for r in (history or {}).get("reports", []) if r.get("order_id") == order["order_id"]] \
                if status == 200 else []
            check("the client's history keeps that report as it was produced (FR10.15)",
                  bool(kept) and kept[0].get("format") == "pdf" and kept[0].get("produced_by") == "admin",
                  f"{status} {str(kept[:1])[:160]}")
        check("reads the audit trail", call("GET", "/audit/events?page_size=5", token=admin)[0] == 200)
        # Phase 4e: groups under 10 transfers are listed as too few cases, never flagged (FR8.13).
        status, qc = call("GET", "/qc/summary", token=admin)
        check("quality control lists the groups with too few cases to flag (FR8.13)",
              status == 200 and (qc.get("too_few_cases") or {}).get("minimum") == 10, f"{status}")
        # Phase 3b: a file imported before is stopped, naming the earlier import, and imported again only when
        # confirmed; its rows already recorded are not imported twice (FR2.35, Phase 2 step 27).
        fields = "et_number,et_date,recipient_tag,farm_location,embryo_stage,embryo_grade"
        csv_text = f"{fields}\n{random.randint(900000, 999999)},{today},{tag}-IMPORT,Rehearsal Farm,6,1\n"
        upload = {"filename": f"{tag.lower()}.csv", "csv_text": csv_text, "mapping": {f: f for f in fields.split(",")},
                  "source_type": "real_internal", "source_reference": "Demo rehearsal: a file sent twice"}
        status, first = call("POST", "/intake/preview", upload, token=admin)
        committed = call("POST", f"/intake/batches/{first.get('batch_id')}/commit", token=admin)[1] if status == 201 else {}
        status_again, stopped = call("POST", "/intake/preview", upload, token=admin)
        detail = stopped.get("detail", {}) if isinstance(stopped, dict) else {}
        check("imports a small file, and the same file again is stopped, naming the earlier import (FR2.35)",
              status == 201 and (committed or {}).get("inserted") == 1 and status_again == 409
              and detail.get("code") == "repeat_file" and detail.get("batch_id") == first.get("batch_id"),
              f"{status} {committed} {status_again} {str(detail)[:120]}")
        status, confirmed = call("POST", "/intake/preview?confirm_repeat=true", upload, token=admin)
        report = (confirmed or {}).get("report", {}) if status == 201 else {}
        check("confirmed, it is a new batch naming the earlier one, and its recorded row is not imported twice",
              (report.get("repeat_of") or {}).get("batch_id") == first.get("batch_id") and report.get("accepted") == 0
              and len(report.get("matching_records", [])) == 1, f"{status} {str(report)[:160]}")

    # ── The laboratory: fresh embryos by hand, the grader (FR3.4, FR6.4) ───────────────────────────────────────────
    role = "lab"
    lab = sign_in("demo_lab", staff)
    transferable = None
    if lab:
        check("opens the laboratory board", call("GET", "/lab/board", token=lab)[0] == 200)
        donor = (call("GET", "/donors/?page_size=1", token=lab)[1] or {}).get("items", [None])[0]
        sire = (call("GET", "/sires/?page_size=1", token=lab)[1] or {}).get("items", [None])[0]
        status, opu = call("POST", "/opu-sessions/", {"donor_id": donor["donor_id"], "opu_date": today,
                                                       "notes": tag}, token=lab)
        status_ivm, ivm = call("POST", f"/lab/opu-sessions/{opu.get('opu_id')}/ivm-batches", {"ivm_date": today}, token=lab)
        status_ivf, batch = call("POST", "/ivf-batches/", {"opu_id": opu.get("opu_id"), "ivm_batch_id": ivm.get("ivm_batch_id"),
                                                          "sire_id": sire["sire_id"], "ivf_date": today,
                                                          "semen_type": "Sexed", "sorted_sex": "Female"}, token=lab)
        check("records an OPU session, its IVM batch and an IVF batch whose semen was sorted to female (FR3.3)",
              (status, status_ivm, status_ivf) == (201, 201, 201) and batch.get("sorted_sex") == "Female",
              f"{status} {status_ivm} {status_ivf}")
        status, embryos = call("POST", f"/lab/ivf-batches/{batch.get('ivf_batch_id')}/embryos", {"embryos": [
            {"stage": 7, "grade": 1, "status": "Transferable", "notes": tag},
            {"stage": 6, "grade": 2, "notes": tag}]}, token=lab)
        lineage_ok = status == 201 and all(e["donor_id"] == donor["donor_id"] and e["sire_id"] == sire["sire_id"]
                                           and e["opu_date"] == today and e["fresh_or_frozen"] == "Fresh" for e in embryos)
        check("records two fresh embryos, each with the batch's donor, sire and OPU date", lineage_ok, f"{status}")
        transferable = embryos[0]["embryo_id"] if lineage_ok else None
        # Phase 4d: stages are not skipped; an embryo from elsewhere says so (FR3.5).
        status_none, _ = call("POST", "/embryos/", {"stage": 7, "grade": 1, "status": "Transferable", "notes": tag},
                              token=lab)
        status_in, brought = call("POST", "/embryos/", {"stage": 7, "grade": 1, "status": "Transferable",
                                                         "origin": "Brought in", "origin_note": tag, "notes": tag},
                                  token=lab)
        check("an embryo made here needs its IVF batch; one brought in is recorded as such (FR3.5)",
              status_none == 422 and status_in == 201 and brought.get("origin") == "Brought in",
              f"{status_none} {status_in}")
        # Phase 3b: Save pressed twice, or retried after a timeout, records once (REL-9, Phase 2 step 31). The screen
        # sends the same key both times; the second answer is the first, replayed.
        key = {"Idempotency-Key": f"rehearsal-{uuid.uuid4().hex}"}
        one = {"embryos": [{"stage": 5, "grade": 2, "notes": f"{tag} sent twice"}]}
        status, first = call("POST", f"/lab/ivf-batches/{batch.get('ivf_batch_id')}/embryos", one, token=lab, extra=key)
        status_again, again = call("POST", f"/lab/ivf-batches/{batch.get('ivf_batch_id')}/embryos", one, token=lab, extra=key)
        check("the same save sent twice records one embryo, the second answer replaying the first (REL-9)",
              status == status_again == 201 and [e["embryo_id"] for e in first] == [e["embryo_id"] for e in again]
              and last_headers.get("idempotent-replayed") == "true", f"{status} {status_again} {last_headers.get('idempotent-replayed')}")
        status, info = call("GET", "/grade/model-info", token=lab)
        check("the grader is installed with its tested figures", status == 200 and info.get("trained") is True, f"{status}")
        if IMAGE.exists():
            body, kind = multipart("image", IMAGE.name, IMAGE.read_bytes(), "image/jpeg")
            status, graded = call("POST", "/grade/embryo", raw=body, content_type=kind, token=lab)
            check("grades an image poor or usable, never a grade", status == 200 and graded.get("answer") in ("poor", "usable"),
                  f"{status} {str(graded)[:160]}")
        else:
            check("grades an image (the Rocha images are unpacked)", False, f"{IMAGE} missing: docs/RUNNING.md §9")

    # ── The veterinarian: transfer, estimate, check (FR4, FR5, AIG-8) ──────────────────────────────────────────────
    role = "vet"
    vet = sign_in("demo_vet", staff)
    if vet:
        status, worklist = call("GET", "/vet/worklist", token=vet)
        check("opens the worklist", status == 200, f"{status}")
        check("the server's today is this laptop's (scripts/demo.ps1 sets its offset)",
              status == 200 and worklist.get("today") == today, f"server {worklist.get('today')}, laptop {today}")
        status, cow = call("POST", "/recipients/", {"tag_id": tag}, token=vet)
        check("registers a recipient", status == 201, f"{status}")
        et_number = random.randint(900000, 999999)
        status, transfer = call("POST", "/transfers/", {"et_number": et_number, "et_date": today,
                                                         "recipient_id": cow.get("recipient_id"), "embryo_id": transferable,
                                                         "transfer_side": "Left", "notes": tag}, token=vet)
        check(f"records ET {et_number} with the laboratory's embryo, its side and notes (FR4.3)",
              status == 201 and transfer.get("transfer_side") == "Left", f"{status} {str(transfer)[:200]}")
        transfer_id = transfer.get("transfer_id") if status == 201 else None
        if transfer_id and transferable:
            status, embryo = call("GET", f"/embryos/{transferable}", token=vet)
            check("the embryo is now Transferred", embryo.get("status") == "Transferred", f"{embryo.get('status')}")
        if transfer_id:
            status, estimate = call("POST", "/predict/pregnancy", {"cl_measure_mm": 18, "embryo_stage": 7, "embryo_grade": 1,
                                                                    "heat_day": 7, "fresh_or_frozen": "Fresh",
                                                                    "transfer_id": transfer_id}, token=vet)
            check("estimates the pregnancy chance, says the model is experimental and keeps its file's hash (AIG-5)",
                  status == 200 and estimate.get("experimental") is True and len(estimate.get("model_sha256") or "") == 64
                  # The served model's summary begins "Experimental"; the demo's labelled model's, "Demonstration:" (DEC-157)
                  and (estimate.get("plain_language_summary") or "").startswith(("Experimental", "Demonstration:")), f"{status}")
            status, recorded = call("POST", f"/vet/transfers/{transfer_id}/pregnancy-checks",
                                    {"check_date": today, "result": "Pregnant", "method": "Ultrasound", "notes": tag}, token=vet)
            check("records the first check", status == 201, f"{status} {str(recorded)[:200]}")
            status, again = call("POST", "/transfers/", {"et_number": et_number + 1 if et_number < 999999 else 900000,
                                                          "et_date": today, "recipient_id": cow.get("recipient_id")}, token=vet)
            check("a second transfer to the pregnant recipient is refused (DEC-87)", status == 409, f"{status}")
        # Phase 3b: a recipient sold or moved takes no embryo from that day on (FR2.27, Phase 1 step 21).
        status, sold = call("POST", "/recipients/", {"tag_id": f"{tag}-SOLD"}, token=vet)
        status_set, marked = call("POST", f"/recipients/{sold.get('recipient_id')}/status",
                                  {"status": "Sold or moved", "status_date": today, "reason": "Sold to another farm"},
                                  token=vet) if status == 201 else (0, {})
        status_t, refused = call("POST", "/transfers/", {"et_number": random.randint(900000, 999999), "et_date": today,
                                                         "recipient_id": sold.get("recipient_id")}, token=vet)
        check("a recipient marked sold or moved takes no transfer from that day (FR2.27)",
              status == 201 and status_set == 200 and (marked or {}).get("status") == "Sold or moved" and status_t == 409,
              f"{status} {status_set} {status_t} {str(refused)[:160]}")

        # Phase 4d: an insemination with sexed semen, then its calving, its days from the insemination worked out.
        status, ai_cow = call("POST", "/recipients/", {"tag_id": f"{tag}-AI"}, token=vet)
        inseminated = (date.today() - timedelta(days=280)).isoformat()
        status_c, cycle = call("POST", "/inseminations/", {"recipient_id": ai_cow.get("recipient_id"),
                                                            "decision": "Inseminated", "insemination_date": inseminated,
                                                            "semen_type": "Sexed", "sorted_sex": "Female"}, token=vet)
        status_k, calved = call("POST", f"/inseminations/{cycle.get('cycle_id')}/calving",
                                {"outcome": "Live Birth", "calving_date": today, "calf_sex": "Female"}, token=vet)
        check("an insemination with sexed semen, then its calving 280 days later (FR4.31, FR4.32)",
              (status, status_c, status_k) == (201, 201, 201) and cycle.get("sorted_sex") == "Female"
              and (calved.get("calving") or {}).get("gestation_days") == 280, f"{status} {status_c} {status_k}")

    # ── The researcher: analytics and the literature (FR7, FR9) ────────────────────────────────────────────────────
    role = "research"
    research = sign_in("demo_research", staff)
    if research:
        check("opens the analytics", call("GET", "/analytics/funnel", token=research)[0] == 200)
        # Phase 4e: the rate is named, and recheck, awaiting and lost to follow-up are counted apart (FR7.23).
        status, kpis = call("GET", "/analytics/kpis", token=research)
        check("the analytics name the PC1 pregnancy rate and count what it leaves out (FR7.23)",
              status == 200 and kpis.get("rate_name") == "PC1 pregnancy rate" and "lost_to_follow_up" in kpis,
              f"{status}")
        status, performance = call("GET", "/predict/performance", token=research)
        check("the model's performance says it is experimental", status == 200 and performance.get("experimental") is True)
        status, declined = call("POST", "/literature/query", {"question": "Will cow 57 get pregnant?"}, token=research)
        check("declines a question about one animal", status == 200 and declined.get("mode") == "declined_case_question",
              f"{status} {str(declined)[:120]}")
        started = time.time()
        status, answer = call("POST", "/literature/query",
                              {"question": "What evidence links progesterone to pregnancy after bovine embryo transfer?"},
                              token=research, timeout=240)
        seconds = time.time() - started
        # The model's answer is shown only when each claim's words come from the passages it cites (FR9.12); this
        # question passed on 18 and 19 November. Another may be answered with the passages alone, as designed.
        # The small local model's wording varies from run to run: when a claim is not carried by its passages, the server
        # withholds the answer and shows the passages with the reason (FR9.12). Both are the designed behaviour.
        answered = answer.get("mode") == "generative_rag" and bool(answer.get("claims")) and all(c.get("citations") for c in answer["claims"])
        withheld = (answer.get("mode") == "extractive_retrieval" and bool(answer.get("citations"))
                    and (answer.get("fallback_reason") or "").startswith("The generated answer said something its cited passages do not say"))
        check("the local model answers from the papers, every claim citing its passages, or the server withholds an answer they do not carry",
              status == 200 and (answered or withheld), f"{status} {answer.get('mode')} {answer.get('fallback_reason')}")
        if status == 200:
            print(f"      mode {answer.get('mode')} in {seconds:.0f} s; {answer.get('corpus_size')} documents searched")

    failed = [r for r in results if not r[2]]
    print(f"\n{len(results) - len(failed)} of {len(results)} rehearsal steps passed. Records made are marked {tag}; "
          "restore the backup taken before this run.")
    return len(failed)


if __name__ == "__main__":
    sys.exit(main())
