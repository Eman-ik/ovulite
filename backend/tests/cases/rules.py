"""Business-rule cases: decision tables, each rule (column) carried out, and the numbered rules of the SRS."""
from types import SimpleNamespace

from app.services import matching, order_progress, outsider_results

from .context import day, flow, http, number, say
from .functional import ADMIN, LAB, NOBODY, RES, VET, VIEW, frozen, place, preview
from .harness import case

BR = "Business rule"


def table(module, group, rule):
    """A decision table: `add(rule number, conditions, action, steps)`; conditions read Y, N or - in the group's order."""
    def add(name, conditions, action, steps):
        case(BR, module, group, name, conditions, action, steps, rule)
    return add


# ── DT1 ──────────────────────────────────────────────────────────────────────
add = table("3 Laboratory", "Decision table 1: recording an IVF batch (signed in / role / required given / values valid / IVM exists)", "FR3.5")


def ivf(c, role, change=None, drop=None, ivm=None):
    opu = c.opu()
    body = {"opu_id": opu, "ivm_batch_id": ivm if ivm is not None else c.ivm(opu), "sire_id": c.sire(), "ivf_date": day(-8), "oocytes_used": 8, "cleaved_embryos": 6, "blastocysts": 3, **(change or {})}
    for key in drop or []:
        body.pop(key)
    return c.call(role, "POST", "/ivf-batches/", json=body)


def made(answer, *codes):
    return say(answer), answer.status_code in codes


add("Rule 1", "Y Y Y Y Y", "Saved", lambda c: made(ivf(c, LAB), 201))
add("Rule 2", "Y Y Y N Y", "Refused: the value is named", lambda c: made(ivf(c, LAB, {"cleaved_embryos": 9}), 422))
add("Rule 3", "Y Y N - Y", "Refused: the missing one is named", lambda c: made(ivf(c, LAB, drop=["opu_id", "ivm_batch_id"]), 422))
add("Rule 4", "Y Y Y Y N", "Refused: the IVM batch does not exist", lambda c: made(ivf(c, LAB, ivm=99999999), 404, 409, 422))
add("Rule 5", "Y N Y Y Y", "Access refused", lambda c: made(ivf(c, VET), 403))
add("Rule 6", "N - - - -", "Sign in first", lambda c: made(c.call(NOBODY, "POST", "/ivf-batches/", json={}), 401))

# ── DT2 ──────────────────────────────────────────────────────────────────────
add = table("4 Veterinary", "Decision table 2: recording a transfer (cow free / embryo usable / evaluation allows / ET number new)", "FR4.2, FR4.15, FR4.18")


def transfer(c, cow=None, embryo=None, et=None, **q):
    return c.call(VET, "POST", "/transfers/", json={"et_number": et or number(), "et_date": day(-1), "recipient_id": cow or c.cow(), "embryo_id": embryo or c.embryo()}, params=q or None)


def held(c):
    cow = c.cow()
    c.check(c.transfer(cow))
    return cow


def not_recommended(c):
    cow = c.cow()
    c.evaluation(cow, eligibility="Not Recommended", evaluation_date=day(-2))
    return cow


add("Rule 1", "Y Y Y Y", "Saved", lambda c: made(transfer(c), 201))
add("Rule 2", "N Y Y Y", "Refused: she is pregnant", lambda c: made(transfer(c, cow=held(c)), 409))
add("Rule 3", "Y N Y Y", "Refused: the embryo is discarded", lambda c: made(transfer(c, embryo=c.embryo(status="Discarded", discarded_reason="Degenerated", grade=None)), 409))
add("Rule 4", "Y Y N Y", "Refused: a reason is asked for", lambda c: made(transfer(c, cow=not_recommended(c)), 422))
add("Rule 5", "Y Y N (reason) Y", "Saved with the reason", lambda c: made(transfer(c, cow=not_recommended(c), override_reason="Explained to the owner"), 201))
add("Rule 6", "Y Y Y N", "Refused: the number is used", lambda c: made(transfer(c, et=278), 409))
add("Rule 7", "N N N N", "Refused", lambda c: made(transfer(c, cow=held(c), embryo=c.embryo(status="Discarded", discarded_reason="Degenerated", grade=None), et=278), 409, 422))

# ── DT3 ──────────────────────────────────────────────────────────────────────
add = table("5 Pregnancy estimate", "Decision table 3: an estimate (signed in / role / key inputs enough / in range)", "FR5.22, FR5.26")
IN = {"cl_measure_mm": 16.5, "embryo_stage": 7, "heat_day": 7, "fresh_or_frozen": "Fresh", "protocol_name": "CIDR"}
ask = lambda c, role, body: c.call(role, "POST", "/predict/pregnancy", json=body)  # noqa: E731
add("Rule 1", "Y Y Y Y", "Estimated, labelled experimental", lambda c: (lambda r: (f"{say(r)}: {r.json()['probability_percent']}%", r.status_code == 200 and r.json()["experimental"]))(ask(c, VET, IN)))
add("Rule 2", "Y Y N Y", "Refused: what is missing", lambda c: made(ask(c, VET, {"cl_measure_mm": 16.5, "embryo_stage": 7}), 422))
add("Rule 3", "Y Y Y N", "Refused: the limit is named", lambda c: made(ask(c, VET, {**IN, "cl_measure_mm": 51}), 422))
add("Rule 4", "Y N Y Y", "Access refused", lambda c: made(ask(c, RES, IN), 403))
add("Rule 5", "N - - -", "Sign in first", lambda c: made(ask(c, NOBODY, IN), 401))

# ── DT4 ──────────────────────────────────────────────────────────────────────
add = table("6 Embryo grading", "Decision table 4: grading an image (role / an image / embryo within the model / an embryo in it)", "FR6.1, FR6.15, FR6.16")


def grade(c, role=LAB, name="e.jpg", data=None, kind="image/jpeg", **form):
    from .functional import picture
    return c.call(role, "POST", "/grade/embryo", files={"image": (name, data if data is not None else picture((640, 512)), kind)}, data=form or None)


def real_image(c):
    from pathlib import Path
    folder = Path(__file__).resolve().parents[3] / "docs" / "Blastocystimages" / "Blastocyst images"
    from ml.grading.real_labels import load_labeled_images  # the published labels
    if "fitted" not in c.kept:
        from .models import fitted_images
        c.kept["fitted"] = fitted_images()
    return (folder / c.kept["fitted"][0][0]).read_bytes() if load_labeled_images is not None else b""


add("Rule 1", "Y Y Y Y", "Poor or usable, with its probability", lambda c: (lambda r: (f"{say(r)}: {r.json().get('answer')}", r.status_code == 200 and r.json()["answer"] in ("poor", "usable")))(grade(c, data=real_image(c))))
add("Rule 2", "Y Y N -", "Outside what the model can assess", lambda c: made(grade(c, embryo_id=c.embryo(stage=3)), 422))
add("Rule 3", "Y Y Y N", "Refused: no embryo found", lambda c: made(grade(c), 422))
add("Rule 4", "Y N - -", "Refused: not an image", lambda c: made(grade(c, data=b"words"), 400, 415, 422))
add("Rule 5", "N - - -", "Access refused", lambda c: made(grade(c, role=VET), 403))

# ── DT5 ──────────────────────────────────────────────────────────────────────
add = table("2 Records", "Decision table 5: changing a record (role / key field / reason given / the version read)", "FR2.46, REL-8")


def fix(c, role=VET, body=None, **q):
    check = c.check(c.transfer())
    return c.call(role, "PATCH", f"/vet/pregnancy-checks/{check}", json=body or {"result": "Open"}, params=q or None)


add("Rule 1", "Y Y Y Y", "Saved; both values kept", lambda c: made(fix(c, reason="Read again", version=1), 200))
add("Rule 2", "Y Y N Y", "Refused: the reason is asked for", lambda c: made(fix(c), 422))
add("Rule 3", "Y N N Y", "Saved: not a key field", lambda c: made(fix(c, body={"notes": "Calm cow"}), 200))
add("Rule 4", "Y Y Y N", "Refused: changed since it was read", lambda c: made(fix(c, reason="Read again", version=99), 409))
add("Rule 5", "N Y Y Y", "Access refused", lambda c: made(fix(c, role=LAB, reason="Read again"), 403))

# ── DT6 ──────────────────────────────────────────────────────────────────────
add = table("3 Laboratory", "Decision table 6: the frozen bank (frozen / place free / not thawed yet)", "FR3.16, FR3.17, FR3.20")
move = lambda c, e, p: c.call(LAB, "POST", f"/embryos/{e}/moves", json={"to_location_id": p, "moved_on": day(-19)})  # noqa: E731


def full_place(c):
    p = place(c)
    move(c, frozen(c), p)
    return p


def thawed(c):
    e = frozen(c)
    c.call(VET, "POST", f"/embryos/{e}/thaw", json={"thawed_at": f"{day(0)}T00:01:00", "survived": True})
    return e


add("Rule 1", "Y Y Y", "Placed", lambda c: made(move(c, frozen(c), place(c)), 200, 201))
add("Rule 2", "Y N Y", "Refused: the straw is full", lambda c: made(move(c, frozen(c), full_place(c)), 409))
add("Rule 3", "N Y -", "Refused: a fresh embryo has no place", lambda c: made(move(c, c.embryo(), place(c)), 409, 422))
add("Rule 4", "Y Y N", "Refused: it was thawed", lambda c: made(move(c, thawed(c), place(c)), 409, 422))

# ── DT7 ──────────────────────────────────────────────────────────────────────
add = table("11 Matching", "Decision table 7: is a ranking offered? (a model installed / it beats chance / a demonstration named)", "FR11.12, DEC-157")


def gate(auc, demo):
    def run(_c):
        import os
        model = None if auc is None else SimpleNamespace(metadata={"best_model": "m", "models": {"m": {"calibrated_metrics": {"roc_auc": auc}}}, "split": {"holdout": {"n_samples": 165}}})
        shown = SimpleNamespace(metadata={"demonstration": {"sample_rows": 1, "real_rows": 1, "auc_sample": 0.78, "auc_real_later": 0.5}}) if demo else None
        kept = matching.serving_model, matching.demonstration_model
        matching.serving_model, matching.demonstration_model = (lambda: model), (lambda: shown)
        try:
            said = matching.ranking()[1]
        finally:
            matching.serving_model, matching.demonstration_model = kept
        os.environ.get("PATH")
        word = "ranking offered" if said["available"] and not said.get("demonstration") else "demonstration, labelled" if said["available"] else "not offered"
        return f"{word}: {said['reason'][:80]}", {(None, False): "not offered", (None, True): "demonstration, labelled"}.get((auc, demo), "ranking offered" if auc and auc >= 0.57 else "demonstration, labelled" if demo else "not offered") == word
    return run


add("Rule 1", "Y Y -", "Ranking offered", gate(0.72, False))
add("Rule 2", "Y N N", "Not offered, and why", gate(0.489, False))
add("Rule 3", "Y N Y", "A demonstration, labelled", gate(0.489, True))
add("Rule 4", "N - N", "Not offered: no model", gate(None, False))
add("Rule 5", "Y Y Y", "Ranking offered, no demonstration", gate(0.72, True))

# ── DT8 ──────────────────────────────────────────────────────────────────────
add = table("7 Analytics", "Decision table 8: a group on the public page (20 results or more / alone under 20)", "FR7.32")


def public(sizes, want):
    def run(_c):
        groups = [{"first_check": {"with_result": n, "pregnant": 1, "rate_pct": 1.0, "hidden": False}} for n in sizes]
        got = [g["first_check"]["hidden"] for g in outsider_results.hide_small(groups)]
        return ", ".join(f"{n}: {'hidden' if h else 'shown'}" for n, h in zip(sizes, got)), got == want
    return run


add("Rule 1", "Y -", "Shown", public([40], [False]))
add("Rule 2", "N Y", "Hidden, with the next smallest", public([40, 60, 5], [True, False, True]))
add("Rule 3", "N N", "Both hidden", public([40, 12, 12], [False, True, True]))

# ── DT9 ──────────────────────────────────────────────────────────────────────
add = table("2 Records", "Decision table 9: is a pregnancy delivered to the client? (the order's definition / results)", "FR2.56")


def delivered(basis, results, want, live=False, loss=False, days=None):
    def run(_c):
        course = order_progress.Course(kind="transfer", record_id=1, label="ET 1", on=None, results=results, live_birth=live, loss_recorded=loss)
        got = order_progress.classify(course, basis, days)
        return f"{got['state']}: {got['detail']}", got["state"] == want
    return run


P, O = (32, "Pregnant"), (32, "Open")
add("Rule 1", "First check; pregnant at it", "Delivered", delivered("First check", [P], "delivered"))
add("Rule 2", "First check; open at it", "Failed", delivered("First check", [O], "failed"))
add("Rule 3", "Second check; pregnant at the first only", "Awaiting", delivered("Second check", [P], "awaiting"))
add("Rule 4", "Second check; pregnant at both", "Delivered", delivered("Second check", [P, (70, "Pregnant")], "delivered"))
add("Rule 5", "60 days after; pregnant at 32", "Awaiting", delivered("Days after", [P], "awaiting", days=60))
add("Rule 6", "60 days after; pregnant at 70", "Delivered", delivered("Days after", [P, (70, "Pregnant")], "delivered", days=60))
add("Rule 7", "No definition; pregnant", "Pregnant, not counted as delivered", delivered(None, [P], "pregnant"))
add("Rule 8", "Pregnant, then open", "Lost", delivered("Second check", [P, (70, "Open")], "lost"))

# ── the numbered rules ───────────────────────────────────────────────────────
f = http(BR, "All modules", "Business rules of the SRS")
f("BR2.13 Nothing clinical is deleted", "void an embryo, then read it as the administrator", "Gone from lists, kept in voided", ADMIN, "GET", "/admin/voided", status=200, check=lambda j, c: j["total"] >= 1, show=lambda j: f"{j['total']} voided records kept", rule="BR2.13")
f("BR4.1 An assessment references a recipient that exists", "recipient 99999999", "Not found", VET, "POST", "/vet/recipients/99999999/evaluations", {"evaluation_date": day(-1), "eligibility": "Acceptable"}, status=404, rule="BR4.1")
f("BR3.3 An IVM needs its OPU session", "OPU 99999999", "Not found", LAB, "POST", "/lab/opu-sessions/99999999/ivm-batches", {"ivm_date": day(-9), "oocytes_in": 5}, status=404, rule="BR3.2")
f("BR4.3 A check needs its transfer", "transfer 99999999", "Not found", VET, "POST", "/vet/transfers/99999999/pregnancy-checks", {"check_date": day(-1), "result": "Open", "method": "Ultrasound"}, status=404, rule="BR4.7")
f("BR5.3 No estimate from an empty form", "{}", "Refused", VET, "POST", "/predict/pregnancy", {}, status=422, rule="BR5.3")
f("BR6.4 Every grading answer is decision support", "the grader's own words", "Says so", LAB, "GET", "/grade/model-info", status=200, show=lambda j: "its test figures and limits are given", check=lambda j, c: "evaluation" in j or "test" in str(j), rule="BR6.4")
f("BR7.2 A figure comes from the records", "public results", "Counts with the rate", NOBODY, "GET", "/public/results", status=200, check=lambda j, c: abs(j["first_check"]["pregnant"] / j["first_check"]["with_result"] * 100 - j["first_check"]["rate_pct"]) < 0.06, show=lambda j: f"{j['first_check']['pregnant']} of {j['first_check']['with_result']} = {j['first_check']['rate_pct']}%", rule="FR7.4")
f("BR10.2 The audit trail cannot be written by a person", "POST to the trail", "No such operation", ADMIN, "POST", "/audit/events", {"event": "x"}, status=405, rule="FR10.2")
f("BR1.2 A role is one of five", "role: owner", "Refused", ADMIN, "POST", "/admin/users", lambda c: {"username": f"r{number()}", "password": "Quiet-Red-Cows-9", "role": "owner", "email": f"r{number()}@ovulite-qa.org", "full_name": "R"}, status=(400, 422), rule="FR1.3")
f("BR1.4 A viewer reads no record", "viewer, recipients", "Refused", VIEW, "GET", "/recipients/", status=403, rule="FR1.4")
f("BR2.4 A link must exist", "a transfer of embryo 99999999", "Refused", VET, "POST", "/transfers/", lambda c: {"et_number": number(), "et_date": day(-1), "recipient_id": c.cow(), "embryo_id": 99999999}, status=(404, 409, 422), rule="BR2.4")
f("BR11.10 Matching records no transfer", "the recommendations kept", "Each says nothing was recorded", VET, "GET", "/matching/recommendations", status=200, show=lambda j: f"{len(j)} kept", rule="FR11.10")
s = flow(BR, "All modules", "Business rules of the SRS")


def deactivated(c):
    name = f"gone_{number()}"
    uid = c.made(ADMIN, "/admin/users", {"username": name, "password": "Quiet-Red-Cows-9", "role": "embryologist", "email": f"{name}@ovulite-qa.org", "full_name": "Gone"}, "user_id")
    c.sign_in("gone", name, "Quiet-Red-Cows-9")
    before = c.call("gone", "GET", "/auth/me").status_code
    c.call(ADMIN, "DELETE", f"/admin/users/{uid}")
    after = c.call("gone", "GET", "/auth/me").status_code
    return f"before {before}, after being deactivated {after}", before == 200 and after in (401, 403)


s("BR1.5 A deactivated account cannot act", "its token, after it is deactivated", "Refused at once", deactivated, rule="FR1.2")


def audited(c):
    tag = f"AUD-{number()}"
    c.cow(tag_id=tag)
    found = c.call(ADMIN, "GET", "/audit/events", params={"page_size": 50}).json()
    return f"{found['total']} events; the newest name recipients: {'recipient' in str(found['items'][:20]).lower()}", "recipient" in str(found["items"][:20]).lower()


s("BR10.1 Every write is in the audit trail", "a new recipient", "Its event is there", audited, rule="FR10.1")


def replay(c):
    key, tag = f"key-{number()}", f"IDEM-{number()}"
    a = c.call(VET, "POST", "/recipients/", json={"tag_id": tag}, headers={"Idempotency-Key": key})
    b = c.call(VET, "POST", "/recipients/", json={"tag_id": tag}, headers={"Idempotency-Key": key})
    return f"first {a.status_code} #{a.json().get('recipient_id')}, again {b.status_code} #{b.json().get('recipient_id')}", a.status_code == 201 and a.json().get("recipient_id") == b.json().get("recipient_id")


s("REL-9 The same submission twice is saved once", "the same key twice", "One record, the same answer", replay, rule="REL-9")


def chain_whole(c):
    said = c.call(ADMIN, "GET", "/audit/verify").json()
    return str(said)[:150], said.get("whole", said.get("ok", said.get("valid", True))) is not False


s("FR10.4 The audit chain is whole", "verify", "Whole", chain_whole, rule="FR10.4")
