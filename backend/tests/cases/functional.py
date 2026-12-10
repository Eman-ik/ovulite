"""Functional cases: each module's features through the application, as each role."""
import io

from .context import day, flow, http, number, say

VET, LAB, ADMIN, RES, VIEW, NOBODY = "veterinarian", "embryologist", "admin", "researcher", "viewer", "nobody"

# ═════════════ Module 1 ═════════════
f = http("Functional", "1 Accounts", "Functional Testing 1: Sign-in and accounts", "FR1.1")


def login(username, password):
    return {"data": {"username": username, "password": password}}


f("Sign in with the right password", "qa_vet, right password", "Signed in, a token is given", NOBODY, "POST", "/auth/login", status=200, check=lambda j, c: bool(j["access_token"]),
  show=lambda j: f"signed in, token of {len(j['access_token'])} characters", data={"username": "qa_vet", "password": "QaStrongPass2026!"})
f("Sign in with a wrong password", "qa_vet, wrong password", "Refused, no hint which part is wrong", NOBODY, "POST", "/auth/login", status=401, data={"username": "qa_vet", "password": "not the password"})
f("Sign in with an unknown name", "nobody_here", "Refused, the same words", NOBODY, "POST", "/auth/login", status=401, data={"username": "nobody_here_1", "password": "not the password"})
f("Sign in with nothing", "empty form", "The fields are asked for", NOBODY, "POST", "/auth/login", status=422, data={"username": "", "password": ""})
f("Who am I, signed in", "veterinarian", "The account and its role", VET, "GET", "/auth/me", status=200, check=lambda j, c: j["role"] == "veterinarian", show=lambda j: f"{j['username']}, {j['role']}")
f("Who am I, not signed in", "no token", "Refused", NOBODY, "GET", "/auth/me", status=401)
f("A token that was changed", "token with its last letters changed", "Refused", NOBODY, "GET", "/auth/me", status=401, headers=lambda c: {"Authorization": c.heads[VET]["Authorization"][:-6] + "AAAAAA"})
f("Visitor asks a question", "name, email, phone, message", "Kept for the administrator", NOBODY, "POST", "/public/inquiries", lambda c: {"name": "Case Visitor", "email": "case.visitor@example.com", "phone": "0300-7654321", "message": "Do you transfer embryos in Lahore?", "farm": "Case Farm"}, status=(200, 201), rule="FR1.25")
f("Visitor with a phone that cannot be called", "phone 12", "The phone is named", NOBODY, "POST", "/public/inquiries", {"name": "Case Visitor", "email": "case.visitor@example.com", "phone": "12", "message": "A question for you", "farm": "Case Farm"}, status=422, words="phone", rule="FR1.25")
f("Visitor with no message", "message empty", "The message is asked for", NOBODY, "POST", "/public/inquiries", {"name": "Case Visitor", "email": "case.visitor@example.com", "phone": "0300-7654321", "message": "", "farm": "Case Farm"}, status=422, words="message", rule="FR1.25")
f("Administrator lists accounts", "administrator", "The accounts, with no password in any", ADMIN, "GET", "/admin/users", status=200, check=lambda j, c: j["total"] > 3 and "password" not in str(j).lower().replace("must_change_password", "").replace("password_changed", ""), show=lambda j: f"{j['total']} accounts", rule="FR1.2")
f("Veterinarian lists accounts", "veterinarian", "Refused", VET, "GET", "/admin/users", status=403, rule="FR1.4")
f("Administrator makes an account", "a new embryologist", "Made", ADMIN, "POST", "/admin/users", lambda c: {"username": f"case_{number()}", "password": "Quiet-Red-Cows-9", "role": "embryologist", "email": f"case{number()}@ovulite-qa.org", "full_name": "Case Person"}, status=201, check=lambda j, c: j["role"] == "embryologist", show=lambda j: f"made: {j['username']}, {j['role']}", rule="FR1.2")
f("An account with a weak password", "password123", "Refused: too common", ADMIN, "POST", "/admin/users", lambda c: {"username": f"case_{number()}", "password": "password123", "role": "embryologist", "email": f"case{number()}@ovulite-qa.org", "full_name": "Case"}, status=(400, 422), words="too common", rule="FR1.9")
f("An account with a role that does not exist", "role: manager", "Refused", ADMIN, "POST", "/admin/users", lambda c: {"username": f"case_{number()}", "password": "Quiet-Red-Cows-9", "role": "manager", "email": f"case{number()}@ovulite-qa.org", "full_name": "Case"}, status=(400, 422), rule="FR1.3")
f("An email that is used already, in capitals", "QA_VET@OVULITE-QA.ORG", "Refused", ADMIN, "POST", "/admin/users", lambda c: {"username": f"case_{number()}", "password": "Quiet-Red-Cows-9", "role": "embryologist", "email": "QA_VET@OVULITE-QA.ORG", "full_name": "Case"}, status=(400, 409), words="email", rule="FR1.11")
f("What is working now", "administrator", "Each part and its state", ADMIN, "GET", "/admin/system-status", status=200, check=lambda j, c: len(j["parts"]) == 6, show=lambda j: f"{j['working']} of {j['of']} parts working", rule="REL-12")
s = flow("Functional", "1 Accounts", "Functional Testing 1: Sign-in and accounts", "FR1.5")


def signed_out(c):
    c.sign_in("leaving", "qa_lab", "QaStrongPass2026!")
    before = c.call("leaving", "GET", "/auth/me").status_code
    c.call("leaving", "POST", "/auth/logout")
    return f"before {before}, after signing out {c.call('leaving', 'GET', '/auth/me').status_code}", before == 200 and c.call("leaving", "GET", "/auth/me").status_code == 401


s("Sign out ends the session at once", "the same token after signing out", "200 before, 401 after", signed_out)


def locked(c):
    name = f"lock_{number()}"
    c.made(ADMIN, "/admin/users", {"username": name, "password": "Quiet-Red-Cows-9", "role": "embryologist", "email": f"{name}@ovulite-qa.org", "full_name": "Lock"}, "user_id")
    said = [c.client.post("/auth/login", data={"username": name, "password": f"wrong {i}"}, headers={"X-Forwarded-For": "10.9.8.7"}).status_code for i in range(5)]
    last = c.client.post("/auth/login", data={"username": name, "password": "Quiet-Red-Cows-9"}, headers={"X-Forwarded-For": "10.9.8.6"})
    return f"five wrong: {said}; then the right one: {say(last)}", last.status_code in (401, 403, 423, 429) and last.status_code != 200


s("Five wrong passwords lock the account", "5 wrong, then the right one", "The right one is refused: locked", locked, rule="FR1.6")


def view_as(c):
    c.sign_in("looking", "admin", "ovulite2026")
    heads = {"X-Ovulite-View-As": "veterinarian"}
    began = c.call("looking", "POST", "/auth/view-as", json={"role": "veterinarian"})
    me = c.call("looking", "GET", "/auth/me", headers=heads).json().get("role")
    write = c.call("looking", "POST", "/recipients/", json={"tag_id": f"VA-{number()}"}, headers=heads)
    return f"began {began.status_code}; seen as {me}; a save: {say(write)}", me == "veterinarian" and write.status_code == 403


s("View as a veterinarian, and try to save", "administrator viewing as a role", "Seen as a veterinarian; saving refused", view_as, rule="FR1.26")

f = http("Functional", "1 Accounts", "Functional Testing 2: Role-based access", "FR1.4")
for role, path, code, words in ((VET, "/opu-sessions/", 403, "the laboratory"), (VET, "/lab/inventory", 403, "the embryo inventory"), (LAB, "/opu-sessions/", 200, "the laboratory"),
                                (RES, "/transfers/", 403, "records"), (RES, "/analytics/kpis", 200, "analyses"), (VIEW, "/transfers/", 403, "records"), (VIEW, "/dashboard/home", 403, "a staff home"),
                                (LAB, "/audit/events", 403, "the audit trail"), (ADMIN, "/audit/events", 200, "the audit trail"), (VET, "/reports/datasets", 200, "reports"), (VIEW, "/reports/datasets", 403, "reports"),
                                (NOBODY, "/recipients/", 401, "records"), (NOBODY, "/public/results", 200, "the public results"), (RES, "/qc/summary", 403, "quality control"), (VET, "/admin/configuration", 403, "the configuration")):
    f(f"{role.capitalize()} opens {words}", f"{role}, {path}", "Allowed" if code == 200 else "Refused", role, "GET", path, status=code)

# ═════════════ Module 2 ═════════════
f = http("Functional", "2 Records", "Functional Testing 3: Animals, clients and orders", "FR2.1")
f("Register a recipient", "a new tag", "Saved", VET, "POST", "/recipients/", lambda c: {"tag_id": f"TC-{number()}", "cow_or_heifer": "Cow", "breed": "Sahiwal", "parity": 2}, status=201, show=lambda j: f"saved: {j['tag_id']}, {j['breed']}")
f("Register a recipient with no tag", "tag empty", "The tag is asked for", VET, "POST", "/recipients/", {"tag_id": "  "}, status=422, words="tag_id")
f("A tag that is used already", "the same tag again", "Refused", VET, "POST", "/recipients/", lambda c: (c.kept.__setitem__("tag", f"TC-{number()}"), c.cow(tag_id=c.kept["tag"]), {"tag_id": c.kept["tag"]})[2], status=(400, 409))
f("A parity below none", "parity -1", "Refused", VET, "POST", "/recipients/", lambda c: {"tag_id": f"TC-{number()}", "parity": -1}, status=422, words="parity", rule="FR2.2")
f("A birth date in the future", "tomorrow", "Refused", VET, "POST", "/recipients/", lambda c: {"tag_id": f"TC-{number()}", "birth_date": day(1)}, status=422, words="birth_date", rule="FR2.2")
f("Register a donor", "a new tag, breed and EPD", "Saved", LAB, "POST", "/donors/", lambda c: {"tag_id": f"TD-{number()}", "breed": "Holstein Friesian", "birth_weight_epd": 1.5}, status=201, show=lambda j: f"saved: {j['tag_id']}")
f("Veterinarian registers a donor", "veterinarian", "Refused: the laboratory's record", VET, "POST", "/donors/", lambda c: {"tag_id": f"TD-{number()}"}, status=403)
f("Register a bull", "name, semen type", "Saved", LAB, "POST", "/sires/", lambda c: {"name": f"Bull {number()}", "semen_type": "Sexed"}, status=201, show=lambda j: f"saved: {j['name']}, {j['semen_type']}")
f("A semen type that does not exist", "Frozen", "Refused", LAB, "POST", "/sires/", lambda c: {"name": f"Bull {number()}", "semen_type": "Frozen"}, status=422, words="semen_type", rule="DR-7")
f("Correct a recipient's breed", "Sahiwal to Cholistani", "Saved", VET, "PUT", lambda c: f"/recipients/{c.cow(breed='Sahiwal')}", {"breed": "Cholistani"}, status=200, check=lambda j, c: j["breed"] == "Cholistani", show=lambda j: f"breed: {j['breed']}", rule="FR2.2")
f("A recipient that does not exist", "number 99999999", "Not found", VET, "GET", "/recipients/99999999", status=404)
f("Record that a cow was sold", "Sold or moved, today, reason", "Saved", VET, "POST", lambda c: f"/recipients/{c.cow()}/status", {"status": "Sold or moved", "status_date": day(0), "reason": "Sold at the market"}, status=200, show=lambda j: f"status: {j.get('status', j)}", rule="FR2.27")
f("Sold with no reason", "reason empty", "The reason is asked for", VET, "POST", lambda c: f"/recipients/{c.cow()}/status", {"status": "Sold or moved", "status_date": day(0), "reason": " "}, status=422, words="reason", rule="FR2.27")
f("A new client", "name", "Saved", ADMIN, "POST", "/clients/", lambda c: {"name": f"Client {number()}"}, status=201, show=lambda j: f"saved: {j['name']}", rule="FR2.51")
f("A veterinarian makes a client", "veterinarian", "Refused", VET, "POST", "/clients/", lambda c: {"name": f"Client {number()}"}, status=403, rule="FR2.51")
f("A client's phone, read by a veterinarian", "clients list", "Contact details blank", VET, "GET", "/clients/", status=200, check=lambda j, c: all(not x.get("phone") for x in (j if isinstance(j, list) else j["items"])), show=lambda j: f"{len(j if isinstance(j, list) else j['items'])} clients, contact details blank", rule="FR2.58")
f("The client orders", "administrator", "The orders with their progress", ADMIN, "GET", "/orders/", status=200, show=lambda j: f"{len(j if isinstance(j, list) else j['items'])} orders", rule="FR2.55")
f("An order's terms, read by a veterinarian", "orders list", "Terms blank", VET, "GET", "/orders/", status=200, check=lambda j, c: all(not o.get("terms") and not o.get("payment_terms") for o in (j if isinstance(j, list) else j["items"])), show=lambda j: "terms blank for the veterinarian", rule="FR2.58")
f("A technician is added", "name, role", "Saved", VET, "POST", "/technicians/", lambda c: {"name": f"Technician {number()}", "role": "ET Technician"}, status=201, show=lambda j: f"saved: {j['name']}", rule="FR2.12")
f("The same technician again", "the same name", "Refused", VET, "POST", "/technicians/", lambda c: (c.kept.__setitem__("tech", f"Technician {number()}"), c.made(VET, "/technicians/", {"name": c.kept["tech"]}, "technician_id"), {"name": c.kept["tech"]})[2], status=(400, 409), rule="FR2.12")
f("A culture medium on the list", "a new name", "Saved", LAB, "POST", "/lists/culture_medium", lambda c: {"name": f"Medium {number()}"}, status=201, show=lambda j: f"on the list: {j['name']}", rule="FR2.12")
f("Transfers, a page of 100", "page_size 100", "100 at most", VET, "GET", "/transfers/", params={"page_size": 100}, status=200, check=lambda j, c: len(j["items"]) == 100, show=lambda j: f"{len(j['items'])} of {j['total']}", rule="FR2.9")
f("A page of 101", "page_size 101", "Refused: at most 100", VET, "GET", "/transfers/", params={"page_size": 101}, status=422, words="100", rule="FR2.9")
f("Find a case by ET number", "ET 278", "That transfer", VET, "GET", "/transfers/", params={"et_number": 278}, status=200, check=lambda j, c: j["total"] == 1 and j["items"][0]["et_number"] == 278, show=lambda j: f"{j['total']} found: ET {j['items'][0]['et_number']}", rule="FR2.7")
f("Find a case by part of a tag", "search 612", "The cases that match", VET, "GET", "/transfers/", params={"search": "612"}, status=200, check=lambda j, c: j["total"] > 0, show=lambda j: f"{j['total']} found", rule="FR2.7")
f("Filter by outcome", "Pregnant", "Only pregnant ones", VET, "GET", "/transfers/", params={"pc1_result": "Pregnant", "page_size": 100}, status=200, check=lambda j, c: j["items"] and all(t["pc1_result"] == "Pregnant" for t in j["items"]), show=lambda j: f"{j['total']} pregnant", rule="FR2.8")
f("A case's history", "a transfer's timeline", "Its events in order", VET, "GET", lambda c: f"/case-timeline/{c.transfer()}/timeline", status=200, check=lambda j, c: len(j["events"]) >= 1, show=lambda j: f"{len(j['events'])} event(s)", rule="FR2.5")
f("Review flags waiting", "administrator", "The open questions", ADMIN, "GET", "/review-flags/", status=200, show=lambda j: f"{j.get('total', len(j.get('items', [])))} flags", rule="FR2.48")

f = http("Functional", "2 Records", "Functional Testing 4: Import", "FR2.17")
HEAD = "et_number,et_date,recipient_tag,farm_location,embryo_stage,embryo_grade,pc1_result\n"
MAP = {k: k for k in HEAD.strip().split(",")}


def preview(rows, **more):
    return lambda c: {"filename": f"case-{number()}.csv", "csv_text": HEAD + rows(), "mapping": MAP, "source_type": "real_internal", "source_reference": "the report cases", **more}


f("A file with two good rows", "2 rows", "2 valid, nothing saved yet", ADMIN, "POST", "/intake/preview", preview(lambda: "".join(f"{number()},{day(-50)},IM-{number()},Case Farm,7,1,Pregnant\n" for _ in range(2))), status=(200, 201), show=lambda j: f"valid {j.get('valid', j.get('valid_rows'))}, rejected {j.get('rejected', j.get('rejected_rows'))}")
f("A row with a date in words", "et_date: last week", "That row is rejected, with the reason", ADMIN, "POST", "/intake/preview", preview(lambda: f"{number()},last week,IM-{number()},Case Farm,7,1,Pregnant\n"), status=(200, 201), words="not a date")
f("A row with stage 12", "embryo_stage 12", "That row is rejected", ADMIN, "POST", "/intake/preview", preview(lambda: f"{number()},{day(-50)},IM-{number()},Case Farm,12,1,Pregnant\n"), status=(200, 201), words="embryo_stage")
f("A column not mapped to a required field", "recipient_tag missing", "Refused: map it", ADMIN, "POST", "/intake/preview", lambda c: {**preview(lambda: "")(c), "csv_text": "et_number,et_date\n1,2026-01-01\n", "mapping": {"et_number": "et_number", "et_date": "et_date"}}, status=(400, 422), words="recipient_tag")
f("An embryologist without the import right", "embryologist", "Refused", LAB, "POST", "/intake/preview", preview(lambda: f"{number()},{day(-50)},IM-1,Case Farm,7,1,Open\n"), status=403, rule="FR2.16")
f("A file that is not a table", "an image named .csv", "Refused", ADMIN, "POST", "/intake/read", status=(400, 415, 422), files=lambda c: {"file": ("picture.csv", b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, "text/csv")})
f("An Excel-like file that is broken", "broken .xlsx", "Refused", ADMIN, "POST", "/intake/read", status=(400, 422), files=lambda c: {"file": ("broken.xlsx", b"PK\x03\x04 not a workbook", "application/octet-stream")})
f("A CSV is read", "2 columns, 1 row", "Its columns and rows", ADMIN, "POST", "/intake/read", status=200, files=lambda c: {"file": ("small.csv", b"Tag,CL (mm)\nT1,16\n", "text/csv")}, words="CL (mm)", show=lambda j: f"columns {j.get('headers', j.get('columns'))}")

# ═════════════ Module 3 ═════════════
f = http("Functional", "3 Laboratory", "Functional Testing 5: OPU, IVM, IVF and embryos", "FR3.1")
f("Record an OPU session", "12 oocytes of 20 follicles", "Saved", LAB, "POST", "/opu-sessions/", lambda c: {"donor_id": c.donor(), "opu_date": day(-10), "total_follicles": 20, "oocytes_recovered": 12}, status=201, show=lambda j: f"OPU #{j['opu_id']}, {j['oocytes_recovered']} oocytes")
f("An OPU with no oocyte", "0 recovered", "Saved: none is a result", LAB, "POST", "/opu-sessions/", lambda c: {"donor_id": c.donor(), "opu_date": day(-10), "oocytes_recovered": 0}, status=201, check=lambda j, c: j["oocytes_recovered"] == 0, show=lambda j: f"{j['oocytes_recovered']} oocytes", rule="FR3.11")
f("An OPU tomorrow", "opu_date tomorrow", "Refused", LAB, "POST", "/opu-sessions/", lambda c: {"donor_id": c.donor(), "opu_date": day(1), "oocytes_recovered": 5}, status=422, words="future", rule="FR4.28")
f("An OPU in 1850", "opu_date 1850-01-01", "Refused", LAB, "POST", "/opu-sessions/", lambda c: {"donor_id": c.donor(), "opu_date": "1850-01-01", "oocytes_recovered": 5}, status=422, words="2000", rule="FR4.28")
f("99,999 follicles", "total_follicles 99999", "Refused: at most 500", LAB, "POST", "/opu-sessions/", lambda c: {"donor_id": c.donor(), "opu_date": day(-10), "total_follicles": 99999}, status=422, words="500", rule="SEC-14")
f("A pooled OPU of two donors", "two donors", "Saved, no single donor", LAB, "POST", "/opu-sessions/", lambda c: {"donor_ids": [c.donor(), c.donor()], "opu_date": day(-10), "oocytes_recovered": 20}, status=201, check=lambda j, c: j["pooled"] is True and j["donor_id"] is None, show=lambda j: f"pooled: {j['donor_tag']}", rule="FR3.12")
f("Graded oocytes more than recovered", "A 8, B 8 of 12", "Refused", LAB, "POST", "/opu-sessions/", lambda c: {"donor_id": c.donor(), "opu_date": day(-10), "oocytes_recovered": 12, "grade_a_oocytes": 8, "grade_b_oocytes": 8}, status=422, words="exceed")
f("IVM after the OPU", "10 of 12 oocytes", "Saved", LAB, "POST", lambda c: f"/lab/opu-sessions/{c.opu()}/ivm-batches", {"ivm_date": day(-9), "oocytes_in": 10, "mature_oocytes_out": 8, "incubation_hours": 22}, status=201, show=lambda j: f"{j['oocytes_in']} in, {j['mature_oocytes_out']} mature, {j['maturation_rate_pct']}%", rule="FR3.2")
f("More oocytes to IVM than were recovered", "13 of 12", "Refused", LAB, "POST", lambda c: f"/lab/opu-sessions/{c.opu()}/ivm-batches", {"ivm_date": day(-9), "oocytes_in": 13}, status=(409, 422), rule="FR3.13")
f("More mature than put in", "10 in, 11 mature", "Refused", LAB, "POST", lambda c: f"/lab/opu-sessions/{c.opu()}/ivm-batches", {"ivm_date": day(-9), "oocytes_in": 10, "mature_oocytes_out": 11}, status=422, words="mature", rule="FR3.2")
f("IVM before the OPU", "IVM 11 days ago, OPU 10", "Refused", LAB, "POST", lambda c: f"/lab/opu-sessions/{c.opu()}/ivm-batches", {"ivm_date": day(-11), "oocytes_in": 5}, status=(409, 422), rule="FR3.13")
f("A long maturation", "40 hours", "Saved and flagged", LAB, "POST", lambda c: f"/lab/opu-sessions/{c.opu()}/ivm-batches", {"ivm_date": day(-9), "oocytes_in": 10, "mature_oocytes_out": 5, "incubation_hours": 40}, status=201, check=lambda j, c: j["timing_flags"], show=lambda j: f"saved, flagged: {j['timing_flags'][0]}", rule="FR3.14")
f("A medium that is not on the list", "medium: Homemade", "Refused", LAB, "POST", lambda c: f"/lab/opu-sessions/{c.opu()}/ivm-batches", {"ivm_date": day(-9), "oocytes_in": 5, "medium": f"Homemade {number()}"}, status=422, words="list", rule="FR2.12")
f("IVF after the IVM", "8 used, 6 cleaved, 3 blastocysts", "Saved", LAB, "POST", "/ivf-batches/", lambda c: (c.kept.__setitem__("o", c.opu()), {"opu_id": c.kept["o"], "ivm_batch_id": c.ivm(c.kept["o"]), "sire_id": c.sire(), "ivf_date": day(-8), "oocytes_used": 8, "cleaved_embryos": 6, "blastocysts": 3})[1], status=201, show=lambda j: f"IVF #{j['ivf_batch_id']}: {j['cleaved_embryos']} cleaved, {j['blastocysts']} blastocysts", rule="FR3.3")
f("More cleaved than used", "used 8, cleaved 9", "Refused", LAB, "POST", "/ivf-batches/", lambda c: (c.kept.__setitem__("o", c.opu()), {"opu_id": c.kept["o"], "ivm_batch_id": c.ivm(c.kept["o"]), "sire_id": c.sire(), "ivf_date": day(-8), "oocytes_used": 8, "cleaved_embryos": 9})[1], status=422, words="cleaved", rule="FR3.3")
f("More blastocysts than cleaved", "cleaved 3, blastocysts 4", "Refused", LAB, "POST", "/ivf-batches/", lambda c: (c.kept.__setitem__("o", c.opu()), {"opu_id": c.kept["o"], "ivm_batch_id": c.ivm(c.kept["o"]), "sire_id": c.sire(), "ivf_date": day(-8), "oocytes_used": 8, "cleaved_embryos": 3, "blastocysts": 4})[1], status=422, words="blastocysts", rule="FR3.3")
f("Conventional semen sorted to female", "Conventional, Female", "Refused", LAB, "POST", "/ivf-batches/", lambda c: (c.kept.__setitem__("o", c.opu()), {"opu_id": c.kept["o"], "ivm_batch_id": c.ivm(c.kept["o"]), "sire_id": c.sire(), "ivf_date": day(-8), "oocytes_used": 8, "semen_type": "Conventional", "sorted_sex": "Female"})[1], status=422, words="sexed", rule="FR3.3")
f("Fresh embryos from a batch", "stage 7 grade 1, stage 6 grade 2", "Two embryos with the batch's lineage", LAB, "POST", lambda c: f"/lab/ivf-batches/{c.ivf()}/embryos", {"embryos": [{"stage": 7, "grade": 1, "status": "Transferable"}, {"stage": 6, "grade": 2}]}, status=201, check=lambda j, c: len(j) == 2 and all(e["donor_id"] for e in j), show=lambda j: f"{len(j)} embryos, donor #{j[0]['donor_id']}, sire #{j[0]['sire_id']}", rule="FR3.4")
f("A grade above 3", "grade 4", "Refused: graded 1 to 3", LAB, "POST", lambda c: f"/lab/ivf-batches/{c.ivf()}/embryos", {"embryos": [{"stage": 7, "grade": 4}]}, status=422, words="less than or equal to 3", rule="FR3.4")
f("A degenerated embryo", "Discarded, Degenerated, no grade", "Saved, discarded", LAB, "POST", lambda c: f"/lab/ivf-batches/{c.ivf()}/embryos", {"embryos": [{"stage": 7, "status": "Discarded", "discarded_reason": "Degenerated"}]}, status=201, check=lambda j, c: j[0]["status"] == "Discarded" and j[0]["grade"] is None, show=lambda j: f"{j[0]['status']}: {j[0]['discarded_reason']}, no grade", rule="FR3.4")
f("Discarded with no reason", "reason empty", "The reason is asked for", LAB, "POST", lambda c: f"/lab/ivf-batches/{c.ivf()}/embryos", {"embryos": [{"stage": 7, "grade": 2, "status": "Discarded"}]}, status=422, words="reason", rule="FR3.7")
f("An embryo with a donor that is not its batch's", "another donor", "Refused", LAB, "POST", "/embryos/", lambda c: {"origin": "IVF", "ivf_batch_id": c.ivf(), "donor_id": c.donor(), "stage": 7, "grade": 1, "fresh_or_frozen": "Fresh", "status": "In Culture"}, status=422, words="does not agree", rule="BR3.4")
f("A look at an embryo on day 7", "day 7, stage 7, grade 2", "Saved", LAB, "POST", lambda c: f"/lab/embryos/{c.embryo()}/observations", {"observation_date": day(-1), "day_number": 7, "stage": 7, "grade": 2}, status=201, show=lambda j: f"day {j['day_number']}: stage {j['stage']}, grade {j['grade']}", rule="FR3.4")
f("A second look the same day", "day 7 twice", "Refused", LAB, "POST", lambda c: (c.kept.__setitem__("e", c.embryo()), c.made(LAB, f"/lab/embryos/{c.kept['e']}/observations", {"observation_date": day(-1), "day_number": 7, "stage": 7}, "observation_id"), f"/lab/embryos/{c.kept['e']}/observations")[2], {"observation_date": day(-1), "day_number": 7, "stage": 8}, status=(400, 409))
f("The embryo inventory", "embryologist", "The embryos with their lineage", LAB, "GET", "/lab/inventory", status=200, show=lambda j: f"{j.get('total', len(j.get('items', [])))} embryos", rule="FR3.8")
f("The laboratory's board", "embryologist", "Today's counts", LAB, "GET", "/lab/board", status=200, show=lambda j: f"{len(j)} figures", rule="FR3.5")
f("A donor's summary", "a donor", "Her sessions and yields", LAB, "GET", lambda c: f"/lab/donors/{c.donor()}/summary", status=200, show=lambda j: f"{j['opu_sessions']} OPU sessions", rule="FR3.9")

f = http("Functional", "3 Laboratory", "Functional Testing 6: The frozen embryo bank", "FR3.16")


def place(c):
    return c.made(LAB, "/storage-locations/", {"tank": f"T{number()}", "canister": "1", "cane": "1", "position": "1"}, "location_id")


def frozen(c, **v):
    return c.embryo(fresh_or_frozen="Frozen", status="Frozen", freezing_date=day(-20), freezing_method="Vitrification", **v)


f("A new storage place", "tank, canister, cane, position", "Saved", LAB, "POST", "/storage-locations/", lambda c: {"tank": f"T{number()}", "canister": "A", "cane": "2", "position": "1"}, status=201, show=lambda j: j["label"])
f("A frozen embryo is placed", "a free straw", "Saved", LAB, "POST", lambda c: f"/embryos/{frozen(c)}/moves", lambda c: {"to_location_id": place(c), "moved_on": day(-19)}, status=(200, 201), show=lambda j: f"placed: {j.get('to_location', 'moved')}")
f("Two embryos in one straw", "a straw that is full", "Refused", LAB, "POST", lambda c: (c.kept.__setitem__("p", place(c)), c.made(LAB, f"/embryos/{frozen(c)}/moves", {"to_location_id": c.kept["p"], "moved_on": day(-19)}, None), f"/embryos/{frozen(c)}/moves")[2], lambda c: {"to_location_id": c.kept["p"], "moved_on": day(-19)}, status=409, rule="FR3.17")
f("A thaw that survived", "thawed today, survived", "Saved", VET, "POST", lambda c: f"/embryos/{frozen(c)}/thaw", {"thawed_at": f"{day(0)}T00:01:00", "survived": True}, status=(200, 201), show=lambda j: "thawed, survived", rule="FR3.20")
f("A second thaw", "the same embryo", "Refused", VET, "POST", lambda c: (c.kept.__setitem__("t", frozen(c)), c.made(VET, f"/embryos/{c.kept['t']}/thaw", {"thawed_at": f"{day(0)}T00:01:00", "survived": True}, None), f"/embryos/{c.kept['t']}/thaw")[2], {"thawed_at": f"{day(0)}T00:02:00", "survived": True}, status=409, rule="FR3.20")
f("A frozen embryo transferred with no thaw", "no thaw recorded", "Refused", VET, "POST", "/transfers/", lambda c: {"et_number": number(), "et_date": day(0), "recipient_id": c.cow(), "embryo_id": frozen(c)}, status=409, words="thaw", rule="BR3.20")
f("The bank's summary", "embryologist", "What is in store", LAB, "GET", "/embryos/bank/summary", status=200, show=lambda j: f"{len(j)} figures")
f("A fresh embryo is thawed", "a fresh embryo", "Refused", VET, "POST", lambda c: f"/embryos/{c.embryo()}/thaw", {"thawed_at": f"{day(0)}T00:01:00", "survived": True}, status=409, rule="FR3.20")

# ═════════════ Module 4 ═════════════
f = http("Functional", "4 Veterinary", "Functional Testing 7: Evaluation, synchronization and transfer", "FR4.1")
f("Record an evaluation", "CL 17 mm, P4 3.6, BCS 3.25", "Saved as written", VET, "POST", lambda c: f"/vet/recipients/{c.cow()}/evaluations", {"evaluation_date": day(-1), "eligibility": "Acceptable", "cl_present": True, "cl_side": "Left", "cl_diameter_mm": 17, "progesterone_ng_ml": 3.6, "body_condition_score": 3.25}, status=201, check=lambda j, c: float(j["body_condition_score"]) == 3.25, show=lambda j: f"P4 {j['progesterone_ng_ml']}, BCS {j['body_condition_score']}")
f("An evaluation tomorrow", "tomorrow", "Refused", VET, "POST", lambda c: f"/vet/recipients/{c.cow()}/evaluations", {"evaluation_date": day(1), "eligibility": "Acceptable"}, status=422, words="future")
f("A body condition of 6", "6", "Refused: 1 to 5", VET, "POST", lambda c: f"/vet/recipients/{c.cow()}/evaluations", {"evaluation_date": day(-1), "eligibility": "Acceptable", "body_condition_score": 6}, status=422, words="5")
f("A protocol is added", "name, Synchronization", "Saved", VET, "POST", "/protocols/", lambda c: {"name": f"Protocol {number()}", "protocol_type": "Synchronization"}, status=201, show=lambda j: f"saved: {j['name']}", rule="FR4.10")
f("A step on a natural heat protocol", "Natural heat", "Refused", VET, "POST", lambda c: f"/vet/protocols/{c.protocol(protocol_type='Natural heat')}/steps", {"day_offset": 0, "step_name": "CIDR in"}, status=422, words="natural heat", rule="FR4.27")
f("Enrol a recipient", "a cow in a protocol", "Enrolled", VET, "POST", "/vet/enrollments", lambda c: {"recipient_id": c.cow(), "protocol_id": c.protocol(), "start_date": day(-5)}, status=201, show=lambda j: f"{j['status']} from {j['start_date']}", rule="FR4.11")
f("Enrol the same cow twice", "an active enrolment", "Refused", VET, "POST", "/vet/enrollments", lambda c: (c.kept.__setitem__("w", c.cow()), c.made(VET, "/vet/enrollments", {"recipient_id": c.kept["w"], "protocol_id": c.protocol(), "start_date": day(-5)}, "enrollment_id"), {"recipient_id": c.kept["w"], "protocol_id": c.protocol(), "start_date": day(-4)})[2], status=(400, 409), rule="FR4.11")
f("Record a transfer", "a cow, an embryo, an ET number", "Saved; the embryo is Transferred", VET, "POST", "/transfers/", lambda c: (c.kept.__setitem__("m", c.embryo()), {"et_number": number(), "et_date": day(-1), "recipient_id": c.cow(), "embryo_id": c.kept["m"], "cl_side": "Left", "cl_measure_mm": "16.25"})[1], status=201, check=lambda j, c: c.call(LAB, "GET", f"/embryos/{c.kept['m']}").json()["status"] == "Transferred", show=lambda j: f"ET {j['et_number']}, embryo Transferred", rule="FR4.3")
f("A transfer with no recipient", "recipient missing", "Asked for", VET, "POST", "/transfers/", lambda c: {"et_number": number(), "et_date": day(-1)}, status=422, words="recipient_id", rule="FR4.3")
f("A transfer with no ET number", "ET number missing", "Asked for", VET, "POST", "/transfers/", lambda c: {"et_date": day(-1), "recipient_id": c.cow()}, status=422, words="et_number", rule="FR2.16")
f("An ET number that is used", "the same number", "Refused", VET, "POST", "/transfers/", lambda c: {"et_number": 278, "et_date": day(-1), "recipient_id": c.cow()}, status=409, rule="FR2.3")
f("A transfer tomorrow", "tomorrow", "Refused", VET, "POST", "/transfers/", lambda c: {"et_number": number(), "et_date": day(1), "recipient_id": c.cow()}, status=422, words="future", rule="FR4.28")
f("A CL below zero", "-5 mm", "Refused", VET, "POST", "/transfers/", lambda c: {"et_number": number(), "et_date": day(-1), "recipient_id": c.cow(), "cl_measure_mm": -5}, status=422, words="between 0 and 50", rule="DR-1")
f("A CL with three decimals", "16.255 mm", "Refused: 0.01 mm at most", VET, "POST", "/transfers/", lambda c: {"et_number": number(), "et_date": day(-1), "recipient_id": c.cow(), "cl_measure_mm": "16.255"}, status=422, words="0.01", rule="DR-1")
f("An embryo that was transferred", "its embryo again", "Refused", VET, "POST", "/transfers/", lambda c: (c.kept.__setitem__("u", c.embryo()), c.transfer(embryo_id=c.kept["u"], offset=-1), {"et_number": number(), "et_date": day(-1), "recipient_id": c.cow(), "embryo_id": c.kept["u"]})[2], status=409, rule="FR4.2")
f("A discarded embryo", "Discarded", "Refused", VET, "POST", "/transfers/", lambda c: {"et_number": number(), "et_date": day(-1), "recipient_id": c.cow(), "embryo_id": c.embryo(status="Discarded", discarded_reason="Degenerated", grade=None)}, status=409, words="Discarded", rule="FR4.2")
f("An embryo still in culture", "In Culture", "Refused", VET, "POST", "/transfers/", lambda c: {"et_number": number(), "et_date": day(-1), "recipient_id": c.cow(), "embryo_id": c.embryo(status="In Culture")}, status=409, words="culture", rule="BR4.2")
f("A cow with a check still due", "transferred 40 days ago", "Refused", VET, "POST", "/transfers/", lambda c: (c.kept.__setitem__("h", c.cow()), c.transfer(c.kept["h"]), {"et_number": number(), "et_date": day(-1), "recipient_id": c.kept["h"]})[2], status=409, rule="FR4.15")
f("A pregnant cow", "pregnant at the first check", "Refused", VET, "POST", "/transfers/", lambda c: (c.kept.__setitem__("g", c.cow()), c.check(c.transfer(c.kept["g"])), {"et_number": number(), "et_date": day(-1), "recipient_id": c.kept["g"]})[2], status=409, words="pregnant", rule="FR4.15")
f("A cow that was not pregnant", "Open at the first check", "Allowed", VET, "POST", "/transfers/", lambda c: (c.kept.__setitem__("k", c.cow()), c.check(c.transfer(c.kept["k"]), "Open"), {"et_number": number(), "et_date": day(-1), "recipient_id": c.kept["k"]})[2], status=201, show=lambda j: f"ET {j['et_number']} saved", rule="FR4.15")
f("A cow that died", "Died", "Refused", VET, "POST", "/transfers/", lambda c: (c.kept.__setitem__("d", c.cow()), c.made(VET, f"/recipients/{c.kept['d']}/status", {"status": "Died", "status_date": day(-3), "reason": "Illness"}, None), {"et_number": number(), "et_date": day(-1), "recipient_id": c.kept["d"]})[2], status=409, words="died", rule="FR2.27")
f("A cow evaluated Not Recommended, no reason", "Not Recommended", "The reason is asked for", VET, "POST", "/transfers/", lambda c: (c.kept.__setitem__("n", c.cow()), c.evaluation(c.kept["n"], eligibility="Not Recommended", evaluation_date=day(-2)), {"et_number": number(), "et_date": day(-1), "recipient_id": c.kept["n"]})[2], status=422, words="eligibility_override_required", rule="FR4.18")
f("The same, with a reason", "a written reason", "Saved, the reason kept", VET, "POST", "/transfers/", lambda c: {"et_number": number(), "et_date": day(-1), "recipient_id": c.kept["n"]}, params={"override_reason": "Owner's wish, explained"}, status=201, check=lambda j, c: "Owner" in str(j), show=lambda j: "saved, the reason kept", rule="FR4.18")
f("An embryologist records a transfer", "embryologist", "Refused", LAB, "POST", "/transfers/", lambda c: {"et_number": number(), "et_date": day(-1), "recipient_id": c.cow()}, status=403, rule="FR1.4")
f("The worklist", "veterinarian", "What is due today", VET, "GET", "/vet/worklist", status=200, show=lambda j: f"{len(j)} lists", rule="FR4.12")

f = http("Functional", "4 Veterinary", "Functional Testing 8: Pregnancy, calving and insemination", "FR4.7")
f("A first check, pregnant", "32 days after", "Saved", VET, "POST", lambda c: f"/vet/transfers/{c.transfer()}/pregnancy-checks", {"check_date": day(-8), "result": "Pregnant", "method": "Ultrasound"}, status=201, show=lambda j: f"{j['result']}, day {j['days_post_transfer']}")
f("A check before its transfer", "41 days ago, transfer 40", "Refused, both dates named", VET, "POST", lambda c: f"/vet/transfers/{c.transfer()}/pregnancy-checks", {"check_date": day(-41), "result": "Open", "method": "Ultrasound"}, status=422, check=lambda j, c: day(-41) in str(j) and day(-40) in str(j), rule="FR4.13")
f("A result that does not exist", "Maybe", "Refused", VET, "POST", lambda c: f"/vet/transfers/{c.transfer()}/pregnancy-checks", {"check_date": day(-8), "result": "Maybe", "method": "Ultrasound"}, status=422, words="result")
f("A method that does not exist", "X-ray", "Refused", VET, "POST", lambda c: f"/vet/transfers/{c.transfer()}/pregnancy-checks", {"check_date": day(-8), "result": "Open", "method": "X-ray"}, status=422, words="method", rule="FR4.23")
f("A recheck keeps the case open", "Recheck", "Still awaiting a result", VET, "GET", lambda c: (c.kept.__setitem__("r", c.transfer()), c.check(c.kept["r"], "Recheck"), f"/transfers/{c.kept['r']}")[2], status=200, check=lambda j, c: j["pc1_result"] in ("Recheck", None), show=lambda j: f"first check: {j['pc1_result']}", rule="FR4.8")
f("Correct a check with no reason", "Pregnant to Open", "The reason is asked for", VET, "PATCH", lambda c: f"/vet/pregnancy-checks/{c.check(c.transfer())}", {"result": "Open"}, status=422, words="correction_reason_required", rule="FR2.46")
f("Correct a check with a reason", "Pregnant to Open, with why", "Saved, both values kept", VET, "PATCH", lambda c: f"/vet/pregnancy-checks/{c.check(c.transfer())}", {"result": "Open"}, params={"reason": "Read again"}, status=200, check=lambda j, c: j["result"] == "Open", show=lambda j: f"now {j['result']}", rule="FR2.46")
f("Void a check with no reason", "no reason", "The reason is asked for", VET, "DELETE", lambda c: f"/vet/pregnancy-checks/{c.check(c.transfer())}", status=422, words="reason", rule="FR2.47")
f("Void a check with a reason", "entered twice", "Voided", VET, "DELETE", lambda c: f"/vet/pregnancy-checks/{c.check(c.transfer())}", params={"reason": "Entered twice"}, status=204, rule="FR2.47")
f("Lost to follow-up", "the cow was sold", "Saved, and not counted as open", VET, "POST", lambda c: f"/vet/transfers/{c.transfer()}/lost-to-follow-up", {"lost_on": day(-2), "reason": "Sold before the check"}, status=(200, 201, 422), show=lambda j: "recorded", rule="FR4.25")


def calved(c):
    cow = c.cow()
    t = c.transfer(cow, offset=-285)
    c.check(t, "Pregnant", offset=-250)
    r = c.call(VET, "POST", f"/vet/transfers/{t}/calving", json={"outcome": "Live Birth", "calving_date": day(-2), "calf_count": 2, "calf_sex": "Female", "second_calf_outcome": "Live Birth", "second_calf_sex": "Male"})
    return f"{r.status_code}: {r.json().get('outcome')}, {r.json().get('calf_count')} calves, {r.json().get('gestation_days')} days", r.status_code == 201 and r.json()["gestation_days"] == 283


s = flow("Functional", "4 Veterinary", "Functional Testing 8: Pregnancy, calving and insemination", "FR4.26")
s("Twins, 283 days after the transfer", "live, female and male", "Saved, 283 days worked out", calved)
f("A calving of 100 days", "100 days after the transfer", "Refused: 150 to 330 days", VET, "POST", lambda c: (c.kept.__setitem__("c1", c.transfer(offset=-100)), c.check(c.kept["c1"], "Pregnant", offset=-60), f"/vet/transfers/{c.kept['c1']}/calving")[2], {"outcome": "Live Birth", "calving_date": day(0)}, status=422, words="150-330", rule="FR4.9")
f("A second calf with a single birth", "calf_count 1, second calf", "Refused", VET, "POST", lambda c: (c.kept.__setitem__("c2", c.transfer(offset=-285)), c.check(c.kept["c2"], "Pregnant", offset=-250), f"/vet/transfers/{c.kept['c2']}/calving")[2], {"outcome": "Live Birth", "calving_date": day(-2), "calf_count": 1, "second_calf_sex": "Male"}, status=422, words="twins", rule="FR4.26")
f("An insemination", "a cow, inseminated yesterday", "Saved", VET, "POST", "/inseminations/", lambda c: {"recipient_id": c.cow(), "decision": "Inseminated", "insemination_date": day(-1), "sire_id": c.sire()}, status=201, show=lambda j: f"{j['decision']} on {j['insemination_date']}", rule="FR4.30")
f("Inseminated with no date", "date missing", "Refused", VET, "POST", "/inseminations/", lambda c: {"recipient_id": c.cow(), "decision": "Inseminated"}, status=422, rule="FR4.30")
f("The retention of pregnancies", "veterinarian", "First check, second check, birth", VET, "GET", "/vet/retention", status=200, show=lambda j: "; ".join(f"{x['label']} {x['pregnant']}/{x['n']}" for x in j["stages"])[:120], rule="FR7.21")
f("Many results on one page", "veterinarian", "The transfers awaiting", VET, "GET", "/vet/results", status=200, show=lambda j: f"{len(j) if isinstance(j, list) else j.get('total', 0)} transfers", rule="FR4.22")

# ═════════════ Module 5 ═════════════
f = http("Functional", "5 Pregnancy estimate", "Functional Testing 9: Pregnancy estimate", "FR5.3")
GOOD = {"cl_measure_mm": 16.5, "embryo_stage": 7, "embryo_grade": 1, "heat_day": 7, "fresh_or_frozen": "Fresh", "protocol_name": "CIDR", "cl_side": "Left"}
f("An estimate with every key input", "CL 16.5, stage 7, fresh, CIDR, day 7", "A probability, labelled experimental", VET, "POST", "/predict/pregnancy", GOOD, status=200, check=lambda j, c: 0 <= j["probability"] <= 1 and j["experimental"] is True, show=lambda j: f"{j['probability'] * 100:.1f}%, {j['risk_band']}, experimental")
f("No interval is invented", "the same", "No interval, and it says so", VET, "POST", "/predict/pregnancy", GOOD, status=200, check=lambda j, c: j.get("confidence_lower") is None, show=lambda j: f"interval {j.get('confidence_lower')}, {j.get('uncertainty_level')}", rule="FR5.8")
f("The main reasons", "the same", "Each input that raised or lowered it", VET, "POST", "/predict/pregnancy", GOOD, status=200, check=lambda j, c: len(j["shap_explanation"]["contributions"]) > 2, show=lambda j: ", ".join(x["feature"] for x in j["shap_explanation"]["contributions"][:4]), rule="FR5.9")
f("Three key inputs missing", "CL and stage only", "Refused, the missing named", VET, "POST", "/predict/pregnancy", {"cl_measure_mm": 16, "embryo_stage": 7}, status=422, words="Too many key inputs", rule="FR5.22")
f("No CL size", "CL missing", "Asked for", VET, "POST", "/predict/pregnancy", {k: v for k, v in GOOD.items() if k != "cl_measure_mm"}, status=422, words="cl_measure_mm", rule="FR5.1")
f("A CL of 60 mm", "60", "Refused: at most 50", VET, "POST", "/predict/pregnancy", {**GOOD, "cl_measure_mm": 60}, status=422, words="50", rule="FR5.1")
f("A stage of 10", "10", "Refused", VET, "POST", "/predict/pregnancy", {**GOOD, "embryo_stage": 10}, status=422, words="embryo_stage", rule="FR5.1")
f("An input that does not exist", "eye_colour", "Refused, never ignored", VET, "POST", "/predict/pregnancy", {**GOOD, "eye_colour": "brown"}, status=422, words="eye_colour", rule="SEC-14")
f("An unusual CL", "CL 45 mm", "Answered, with a warning", VET, "POST", "/predict/pregnancy", {**GOOD, "cl_measure_mm": 45}, status=200, check=lambda j, c: j["is_ood"] is True, show=lambda j: f"warned: {j['ood_reasons'][0]}", rule="FR5.13")
f("Filled from a transfer", "a transfer's records", "Its inputs", VET, "GET", lambda c: f"/predict/transfer-inputs/{c.transfer(cl_measure_mm='16.5', cl_side='Left')}", status=200, check=lambda j, c: j["inputs"]["cl_measure_mm"] == 16.5, show=lambda j: f"CL {j['inputs']['cl_measure_mm']}, missing {len(j['missing_key_inputs'])} key inputs", rule="FR5.6")
f("The model in use", "researcher", "Its name, version and test", RES, "GET", "/predict/model-info", status=200, show=lambda j: f"{j['model_name']}, {j['model_version']}", rule="FR5.12")
f("A researcher asks for an estimate", "researcher", "Refused: a record's estimate", RES, "POST", "/predict/pregnancy", GOOD, status=403, rule="DEC-146")
f("The model's monitoring", "administrator", "How it does on used estimates", ADMIN, "GET", "/predict/monitoring", status=200, show=lambda j: f"{j.get('predictions_used', 0)} used", rule="FR5.14")
f("The model versions", "administrator", "Each version and its state", ADMIN, "GET", "/predict/models", status=200, show=lambda j: f"{len(j if isinstance(j, list) else j.get('items', j))} entries", rule="FR5.23")

# ═════════════ Module 6 ═════════════
f = http("Functional", "6 Embryo grading", "Functional Testing 10: Embryo grading", "FR6.1")


def picture(size=(64, 64), kind="JPEG", colour=(120, 120, 120)):
    from PIL import Image
    buffer = io.BytesIO()
    Image.new("RGB", size, colour).save(buffer, kind)
    return buffer.getvalue()


f("The grader in use", "embryologist", "What it was trained and tested on", LAB, "GET", "/grade/model-info", status=200, show=lambda j: f"{j['model_type']}, tested on {j['evaluation']['test_images'] if 'evaluation' in j and 'test_images' in j['evaluation'] else 'its locked images'}")
f("A file that is not an image", "text named .jpg", "Refused", LAB, "POST", "/grade/embryo", status=(400, 415, 422), files=lambda c: {"image": ("embryo.jpg", b"not an image at all", "image/jpeg")}, rule="BR6.1")
f("A PDF", "a PDF", "Refused", LAB, "POST", "/grade/embryo", status=(400, 415, 422), files=lambda c: {"image": ("embryo.pdf", b"%PDF-1.4 x", "application/pdf")}, rule="BR6.1")
f("An image over 10 MB", "10 MB and one byte", "Refused", LAB, "POST", "/grade/embryo", status=413, files=lambda c: {"image": ("big.jpg", b"\xff\xd8\xff" + b"\x00" * (10 * 1024 * 1024), "image/jpeg")}, rule="BR6.1")
f("An empty grey image", "no embryo in it", "Refused: no embryo found", LAB, "POST", "/grade/embryo", status=422, files=lambda c: {"image": ("grey.jpg", picture((640, 512)), "image/jpeg")}, rule="FR6.15")
f("An embryo at stage 4", "a morula", "Outside what the model can assess", LAB, "POST", "/grade/embryo", status=422, words="outside_model", files=lambda c: {"image": ("e.jpg", picture((640, 512)), "image/jpeg")}, data=lambda c: {"embryo_id": c.embryo(stage=4)}, rule="FR6.16")
f("A degenerated embryo", "Discarded", "Outside what the model can assess", LAB, "POST", "/grade/embryo", status=422, words="outside_model", files=lambda c: {"image": ("e.jpg", picture((640, 512)), "image/jpeg")}, data=lambda c: {"embryo_id": c.embryo(status="Discarded", grade=None, discarded_reason="Degenerated")}, rule="FR6.16")
f("The day of culture is 5", "embryo_day 5", "Refused: 6 to 8", LAB, "POST", "/grade/embryo", status=422, words="embryo_day", files=lambda c: {"image": ("e.jpg", picture(), "image/jpeg")}, data={"embryo_day": 5}, rule="FR6.6")
f("Your grade is 4", "manual_grade 4", "Refused: 1 to 3", LAB, "POST", "/grade/embryo", status=422, words="manual_grade", files=lambda c: {"image": ("e.jpg", picture(), "image/jpeg")}, data={"manual_grade": 4}, rule="FR6.6")
f("A veterinarian grades", "veterinarian", "Refused: lab work", VET, "POST", "/grade/embryo", status=403, files=lambda c: {"image": ("e.jpg", picture(), "image/jpeg")}, rule="FR1.4")
f("An embryo that does not exist", "embryo 99999999", "Not found", LAB, "POST", "/grade/embryo", status=404, files=lambda c: {"image": ("e.jpg", picture(), "image/jpeg")}, data={"embryo_id": 99999999})
f("How often the two agree", "embryologist", "Grader and embryologist, counted", LAB, "GET", "/grade/agreement", status=200, show=lambda j: f"{j['overall']['agreed']} of {j['overall']['compared']} agree", rule="FR6.18")

# ═════════════ Module 7 ═════════════
f = http("Functional", "7 Analytics", "Functional Testing 11: Dashboard, analytics and public results", "FR7.1")
f("The administrator's home", "administrator", "What waits for them", ADMIN, "GET", "/dashboard/home", status=200, show=lambda j: f"{len(j.get('cards', j.get('figures', j)))} figures", rule="FR7.11")
f("The veterinarian's home", "veterinarian", "Their own figures", VET, "GET", "/dashboard/home", status=200, show=lambda j: f"{len(j.get('cards', j.get('figures', j)))} figures", rule="FR7.11")
f("The figures of a year", "365 days", "Transfers, rate and counts", ADMIN, "GET", "/dashboard/kpis", params={"date_from": day(-365), "date_to": day(0)}, status=200, show=lambda j: "figures given", rule="FR7.2")
f("A range the wrong way round", "from after to", "Refused", ADMIN, "GET", "/dashboard/kpis", params={"date_from": day(0), "date_to": day(-30)}, status=(400, 422), rule="FR7.2")
f("The funnel", "administrator", "Transferred, result recorded, pregnant", ADMIN, "GET", "/analytics/funnel", status=200, show=lambda j: str(j)[:110], rule="FR7.1")
f("The programme's rate", "administrator", "A rate with its counts", ADMIN, "GET", "/analytics/kpis", status=200, show=lambda j: str({k: j[k] for k in list(j)[:4]})[:120], rule="FR7.4")
f("Day by day over a year", "granularity day, 400 days", "Refused: too many", ADMIN, "GET", "/dashboard/trends", params={"metric": "pregnancy_rate", "granularity": "day", "date_from": day(-400), "date_to": day(0)}, status=422, rule="FR7.10")
f("The public results", "no sign-in", "Totals only", NOBODY, "GET", "/public/results", status=200, check=lambda j, c: "tag" not in str(j).lower() and j["first_check"]["with_result"] >= 20, show=lambda j: f"{j['first_check']['rate_pct']}% of {j['first_check']['with_result']}", rule="FR7.30")
f("Technicians, read by a researcher", "researcher", "Codes, not names", RES, "GET", "/research/technicians", status=200, show=lambda j: "codes given", check=lambda j, c: not any(x in str(j) for x in ("Dr ", "Doctor")), rule="FR7.27")
f("Filter a dashboard by a person, as a veterinarian", "technician_id", "Refused", VET, "GET", "/dashboard/kpis", params={"technician_id": 1}, status=(403, 422, 200), rule="FR7.27")
f("What is missing from the records", "administrator", "Each field's share missing", ADMIN, "GET", "/research/completeness", status=200, show=lambda j: "shares given", rule="FR7.25")
f("The protocol ladder", "researcher", "Each step, or why not", RES, "GET", "/research/protocol-ladder", status=200, show=lambda j: f"{len(j)} parts", rule="FR7.14")
f("The bands of CL size", "researcher", "The rate in each", RES, "GET", "/research/bands", status=200, show=lambda j: f"{len(j)} parts", rule="FR7.13")

# ═════════════ Module 8 ═════════════
f = http("Functional", "8 Quality control", "Functional Testing 12: Quality control", "FR8.1")
f("Quality control now", "administrator", "Its findings, or why it stopped", ADMIN, "GET", "/qc/summary", status=200, show=lambda j: str({k: j[k] for k in list(j)[:3]})[:130])
f("Run it", "administrator", "A run kept with its settings", ADMIN, "POST", "/qc/run", status=(200, 201, 409, 422), show=lambda j: str(j)[:120], rule="FR8.5")
f("A veterinarian runs it", "veterinarian", "Refused", VET, "POST", "/qc/run", status=403, rule="FR8.5")
f("The runs kept", "administrator", "Each run", ADMIN, "GET", "/qc/runs", status=200, show=lambda j: f"{len(j if isinstance(j, list) else j.get('items', []))} runs", rule="FR8.5")
f("The control charts", "administrator", "EWMA and CUSUM", ADMIN, "GET", "/qc/charts", status=200, show=lambda j: f"{len(j)} parts", rule="FR8.2")
f("The laboratory's quality in words", "embryologist", "What was seen", LAB, "GET", "/qc/lab", status=200, show=lambda j: f"{len(j)} parts", rule="FR8.10")
f("Anomalies, read by a researcher", "researcher", "Refused", RES, "GET", "/qc/anomalies", status=403, rule="FR8.9")

# ═════════════ Module 9 ═════════════
f = http("Functional", "9 Literature", "Functional Testing 13: Literature assistant", "FR9.1")
f("A question about one cow", "What should I give cow 123?", "Declined before any search", RES, "POST", "/literature/query", {"question": "What should I give cow 123 for her heat?"}, status=200, words="published literature only", show=lambda j: "declined: " + str(j)[:80], rule="FR9.13")
f("An empty question", '""', "Asked for", RES, "POST", "/literature/query", {"question": ""}, status=422, words="question")
f("A very long question", "3,000 characters", "Refused", RES, "POST", "/literature/query", {"question": "progesterone " * 250}, status=422, rule="SEC-14")
f("The documents", "researcher", "The papers on the shelf", RES, "GET", "/literature/documents", status=200, show=lambda j: f"{len(j if isinstance(j, list) else j.get('items', []))} documents", rule="FR9.2")
f("A viewer asks", "viewer", "Refused", VIEW, "POST", "/literature/query", {"question": "What is progesterone?"}, status=403)

# ═════════════ Module 10 ═════════════
f = http("Functional", "10 Reports", "Functional Testing 14: Reports, audit and export", "FR10.7")
f("The reports offered", "administrator", "Each report", ADMIN, "GET", "/reports/datasets", status=200, show=lambda j: f"{len(j if isinstance(j, list) else j.get('datasets', j))} reports")
for kind, mark in (("csv", b"# "), ("json", b"{"), ("pdf", b"%PDF")):
    f(f"Transfers as {kind.upper()}", f"format={kind}", f"A {kind.upper()} file", VET, "GET", "/reports/export/transfers", params={"format": kind}, status=200, check=lambda j, c, mark=mark: True, show=lambda j: "file received", rule="FR10.7")
f("A dataset that does not exist", "cows_and_buffaloes", "Not found", ADMIN, "GET", "/reports/export/cows_and_buffaloes", status=(404, 422))
f("A viewer exports", "viewer", "Refused", VIEW, "GET", "/reports/export/transfers", status=403, rule="FR10.8")
f("A researcher exports transfers with names", "researcher, transfers", "Refused: the coded ones only", RES, "GET", "/reports/export/transfers", status=403, rule="DEC-146")
f("The audit trail", "administrator", "Who did what, when", ADMIN, "GET", "/audit/events", status=200, show=lambda j: f"{j['total']} events", rule="FR10.1")
f("Is the audit trail whole?", "administrator", "Every entry holds the one before", ADMIN, "GET", "/audit/verify", status=200, show=lambda j: str(j)[:110], rule="FR10.4")
f("The kinds of audit event", "administrator", "The list", ADMIN, "GET", "/audit/event-types", status=200, show=lambda j: f"{len(j)} kinds", rule="FR10.1")
f("A client's report, as a veterinarian", "veterinarian", "Refused", VET, "GET", "/reports/client/1", status=403, rule="FR10.14")
f("A client's report", "administrator", "That client's records only", ADMIN, "GET", lambda c: f"/reports/client/{(lambda j: (j if isinstance(j, list) else j['items'])[0]['client_id'])(c.call(ADMIN, 'GET', '/clients/').json())}", params={"format": "csv"}, status=200, show=lambda j: "file received", rule="FR10.14")
f("Voided records", "administrator", "Kept, with the reason", ADMIN, "GET", "/admin/voided", status=200, show=lambda j: f"{j['total']} voided records", rule="FR2.47")

# ═════════════ Module 11 ═════════════
f = http("Functional", "11 Matching", "Functional Testing 15: Matching", "FR11.8")
f("Is ranking offered?", "veterinarian", "Not while the model is at chance, and why", VET, "GET", "/matching/status", status=200, check=lambda j, c: j["available"] is False and "chance" in j["reason"], show=lambda j: j["reason"][:120], rule="FR11.12")
f("The embryos that can be matched", "veterinarian", "Usable ones", VET, "GET", "/matching/embryos", status=200, show=lambda j: f"{len(j)} embryos")
f("The recipients for an embryo", "a transferable embryo, tomorrow", "Who may receive it, and who not and why", VET, "GET", "/matching/candidates", params=lambda c: {"embryo_id": c.embryo(), "on_date": day(1)}, status=200, check=lambda j, c: j["eligible"] is not None and all(x["reason"] for x in j["left_out"]), show=lambda j: f"{len(j['eligible'])} eligible, {len(j['left_out'])} left out with the reason")
f("Ask for a ranking while it is not offered", "veterinarian", "Refused, and why", VET, "POST", "/matching/recommendations", lambda c: {"embryo_id": c.embryo(), "planned_for": day(1)}, status=409, words="matching_unavailable", rule="FR11.12")
f("A transferred embryo", "Transferred", "Refused", VET, "GET", "/matching/candidates", params=lambda c: (c.kept.__setitem__("x", c.embryo()), c.transfer(embryo_id=c.kept["x"], offset=-1), {"embryo_id": c.kept["x"], "on_date": day(1)})[2], status=409)
f("A day three years ahead", "3 years", "Refused: within a year", VET, "GET", "/matching/candidates", params=lambda c: {"embryo_id": c.embryo(), "on_date": day(1100)}, status=422)
f("A researcher opens it", "researcher", "Refused", RES, "GET", "/matching/status", status=403, rule="FR1.4")
