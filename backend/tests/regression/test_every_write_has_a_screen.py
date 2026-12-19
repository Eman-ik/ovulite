"""Regression: what the API lets a person write, a screen lets them write (DEC-154).

On 25 November some operations had no screen: an evaluation could not be recorded, an animal's details, a check, a calving, an IVM batch
or an observation could not be corrected, a transfer, an embryo, a check or a treatment could not be voided, and no protocol or technician
could be added, though each requirement was marked Built on its API. A new write operation fails here until a screen calls it, or it is
listed below with the reason.
"""
import re
from pathlib import Path

from app.main import app

SRC = Path(__file__).resolve().parents[3] / "frontend" / "src"
FILES = {p.relative_to(SRC).as_posix(): p.read_text(encoding="utf-8") for p in SRC.rglob("*.ts*")}

NO_SCREEN = {
    "POST /storage-locations/": "one place, for scripts and older callers: the bank's screen adds a cane's positions through /storage-locations/batch (DEC-179)",
    "POST /auth/register-organization": "answers 410 for everyone: OVULITE runs as one organization",
    "POST /auth/seed": "the first administrator of a development server",
    "POST /analytics/run": "kept for scripts: the analysis pages read the records themselves (DEC-193), so nothing is recomputed by hand",
    "POST /grade/upload": "the grading routes keep the image they grade",
    "POST /protocol-logs/": "a treatment given is recorded on its enrolment's step",
    "POST /import/csv": "kept for older callers: the import screen sends every file to /intake/read",
    "POST /import/file": "kept for scripts: Edit records' image-archive and CSV buttons were removed (owner, 13 December), the "
                         "import screen reads files through /intake/read",
    "POST /import/seed-from-disk": "answers 410: no records are made from files on the server",
    "DELETE /donors/{donor_id}": "'In use' on the donor's page", "DELETE /recipients/{recipient_id}": "'In use' on the recipient's page",
    "DELETE /sires/{sire_id}": "'In use' on the sire's page", "DELETE /protocols/{protocol_id}": "'Offered on forms' on the protocol",
    "DELETE /technicians/{technician_id}": "'Offered on forms' in Settings",
    "POST /consultations/": "only leads from the public page are taken (owner, 10 December; DEC-171)",
    "PATCH /consultations/{request_id}": "consultation requests have no screen since DEC-171; the kept ones stay readable",
    "DELETE /consultations/{request_id}": "consultation requests have no screen since DEC-171",
}
# Calls whose address this test cannot read from the text: the file, and what it must hold.
NAMED_ANOTHER_WAY = {
    "POST /donors/": ("features/animals/RegisterAnimalPage.tsx", "(ENDPOINT[kind]"), "POST /recipients/": ("features/animals/RegisterAnimalPage.tsx", "(ENDPOINT[kind]"),
    "POST /sires/": ("features/animals/RegisterAnimalPage.tsx", "(ENDPOINT[kind]"),
    "POST /public/visit": ("lib/publicVisit.ts", "/public/visit"),
    "POST /organizations/{organization_id}/invitations/{invitation_id}/cancel": ("features/settings/InvitationsSection.tsx", "/cancel`"),
    "DELETE /orders/lines/{line_id}/transfers/{transfer_id}": ("features/orders/OrdersPages.tsx", '? "transfers" : "inseminations"}'),
    "DELETE /orders/lines/{line_id}/inseminations/{cycle_id}": ("features/orders/OrdersPages.tsx", '? "transfers" : "inseminations"}'),
}


def first_argument(text: str) -> str:
    """The first argument of a call: up to the comma or bracket outside quotes and ${}."""
    depth, quote, argument = 0, None, ""
    for c in text[:500]:
        if quote:
            argument += c
            if c == quote and depth == 0:
                quote = None
            elif quote == "`":
                depth += {"{": 1, "}": -1}.get(c, 0)
            continue
        if c in "\"'`":
            quote = c
        elif c in ",)":
            break
        argument += c
    return argument.strip()


def shape(address: str) -> str:
    return re.sub(r"\$\{[^}]*\}", "{}", address).split("?")[0].rstrip("/")


def called() -> set[tuple[str, str]]:
    found = set()
    for text in FILES.values():
        for m in re.finditer(r"\bapi\s*\.\s*(post|put|patch|delete)\s*(?:<[^(]*?>)?\(\s*", text):
            for literal in re.findall(r"""["'`]([^"'`]*(?:\$\{[^}]*\}[^"'`]*)*)["'`]""", first_argument(text[m.end():])):
                if "/" in literal:
                    found.add((m.group(1), shape(literal)))
        for block in re.findall(r"<CorrectRecord\b.*?/>", text, re.S):
            address = re.search(r"url=\{\(n\) => `([^`]+)`\}", block) or re.search(r"url=\{\(id\) => `([^`]+)`\}", block)
            assert address, block[:120]
            if "fields={[]}" not in block:
                found.add(("put" if 'method="put"' in block else "patch", shape(address.group(1))))
            if "voidable=" in block:
                found.add(("delete", shape(address.group(1))))
    return found


def test_every_write_of_the_api_is_on_a_screen():
    calls, missing = called(), []
    for path, operations in app.openapi()["paths"].items():
        wanted = re.sub(r"\{[^}]+\}", "{}", path).rstrip("/").split("/")
        for method in set(operations) & {"post", "put", "patch", "delete"}:
            operation = f"{method.upper()} {path}"
            if operation in NO_SCREEN or operation in NAMED_ANOTHER_WAY:
                continue
            if not any(m == method and len(s.split("/")) == len(wanted)
                       and all(a == b or "{}" in (a, b) or "{}" in b for a, b in zip(wanted, s.split("/"))) for m, s in calls):
                missing.append(operation)
    assert not missing, missing


def test_what_is_listed_by_hand_still_holds():
    operations = {f"{m.upper()} {p}" for p, ops in app.openapi()["paths"].items() for m in ops}
    assert set(NO_SCREEN) | set(NAMED_ANOTHER_WAY) <= operations
    for operation, (name, words) in NAMED_ANOTHER_WAY.items():
        assert words in FILES[name], operation
    assert sum('key: "active"' in FILES[n] for n in ("features/recipients/RecipientDetailPage.tsx", "features/animals/AnimalDetailPage.tsx",
                                                     "features/treatments/ProtocolSchedulesPage.tsx", "features/settings/TechniciansPanel.tsx")) == 4


def test_a_form_offers_no_one_retired():
    for name in ("features/transfers/TransferFormPage.tsx", "features/insemination/InseminationPage.tsx", "features/recipients/RecordEvaluation.tsx", "features/opu/NewOpuPage.tsx"):
        assert re.search(r"filter\(\(t\) => t\.active", FILES[name]), name
    for name in ("features/transfers/TransferFormPage.tsx", "features/insemination/InseminationPage.tsx", "features/treatments/SynchronizationPage.tsx"):
        assert "p.active !== false" in FILES[name], name
    # An empty list offers "Unknown", never invented names (the estimate's form offered "ET Team A").
    assert not re.search(r"ET Team [A-C]", FILES["features/ai/PregnancyPredictionPage.tsx"])


def test_a_recipients_treatments_are_read_for_her_alone(client, auth_headers):
    cows = [client.post("/recipients/", headers=auth_headers, json={"tag_id": f"TREAT-{n}"}).json()["recipient_id"] for n in (1, 2)]
    protocol = client.post("/protocols/", headers=auth_headers, json={"name": "Treat protocol", "protocol_type": "Synchronization"}).json()["protocol_id"]
    for cow in cows:
        made = client.post("/vet/enrollments", headers=auth_headers, json={"recipient_id": cow, "protocol_id": protocol, "start_date": "2026-11-01"})
        assert made.status_code == 201, made.text
        logged = client.post("/protocol-logs/", headers=auth_headers, json={"enrollment_id": made.json()["enrollment_id"], "step_name": f"CIDR {cow}", "step_date": "2026-11-01"})
        assert logged.status_code == 201, logged.text
    hers = client.get("/protocol-logs/", headers=auth_headers, params={"recipient_id": cows[0]}).json()["items"]
    assert [h["step_name"] for h in hers] == [f"CIDR {cows[0]}"]
    voided = client.delete(f"/protocol-logs/{hers[0]['log_id']}", headers=auth_headers, params={"reason": "Entered twice"})
    assert voided.status_code == 204
    assert client.get("/protocol-logs/", headers=auth_headers, params={"recipient_id": cows[0]}).json()["items"] == []
