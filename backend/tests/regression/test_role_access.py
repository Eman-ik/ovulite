"""Regression: who reaches which part of the API (SRS FR1.4, §2.3.1; PLAN step 2.1).

Viewers are outside prospects, yet on 1 November 2026 a viewer read 46 staff endpoints, from transfers to the lab
board (SEC-17). Veterinarians could open lab work and run embryo grading, which the owner gave to the lab (DEC-82).
Research views were open to every signed-in user, against DEC-24.

ACCESS lists every operation with the roles that reach it. A new endpoint fails the first test until someone decides who
may use it and adds it here. The tests below it check the table against the decisions, so the table cannot drift from
them, and the last tests call the running application as each role.
"""
import pytest

from app.api.dashboard import DASHBOARD_SCOPE
from app.main import app

from .two_organizations import add_user, headers, login

# A administrator, E embryologist, V veterinarian, R researcher, W viewer. "public" needs no sign-in.
CODES = {"admin": "A", "embryologist": "E", "veterinarian": "V", "researcher": "R", "viewer": "W"}
SYNONYMS = {"organization_admin": "admin", "et team": "veterinarian"}

ACCESS = {
    "GET /admin/configuration": "A",  # every configurable value and its changes (MAINT-8)
    "GET /admin/page-visits": "A",
    "GET /admin/roles": "A",
    "GET /admin/system-status": "A",  # what is working now (REL-12)
    "GET /admin/users": "A",
    "GET /admin/voided": "A",  # voided records, for administrators only (FR2.47, migration 026)
    "POST /admin/users": "A",
    "DELETE /admin/users/{user_id}": "A",
    "GET /admin/users/{user_id}": "A",
    "PUT /admin/users/{user_id}": "A",
    "POST /admin/users/{user_id}/approve": "A",
    "POST /admin/users/{user_id}/password": "A",
    "POST /admin/users/{user_id}/reject": "A",
    "POST /admin/users/{user_id}/unlock": "A",
    "GET /analytics/biomarkers": "AR",
    "GET /analytics/breeds": "AR",
    "GET /analytics/donors": "AR",
    "GET /analytics/donors/trends": "AR",
    "GET /analytics/funnel": "AR",
    "GET /analytics/groups": "AR",  # counts for the analysis pages: no record leaves (DEC-146)
    "GET /analytics/kpis": "AR",
    "GET /analytics/laboratory": "AR",
    "GET /analytics/explore": "AR",  # the analysis pages' counts under the dashboard's filters, with names (DEC-193)
    "GET /analytics/protocols": "AR",
    "GET /analytics/protocols/importance": "AR",
    "GET /analytics/protocols/regression": "AR",
    "POST /analytics/run": "A",
    "GET /analytics/trends": "AR",
    "GET /audit/event-types": "A",
    "GET /audit/events": "A",
    "GET /audit/verify": "A",
    "POST /auth/google": "public",
    "POST /auth/google/mock": "public",
    "GET /auth/invitations/{token}": "public",
    "POST /auth/invitations/{token}/accept": "public",
    "POST /auth/confirm-email": "public",   # an emailed link (FR1.24)
    "POST /auth/forgot-password": "public",  # (FR1.10)
    "POST /auth/reset-password": "public",
    "POST /auth/google/sign-up": "public",  # (FR1.23)
    "POST /auth/view-as": "A",  # (FR1.26)
    "POST /auth/login": "public",
    "POST /auth/change-password": "AEVRW",
    "POST /auth/logout": "AEVRW",
    "GET /auth/me": "AEVRW",
    "POST /auth/refresh": "public",
    "POST /auth/register": "public",
    "POST /auth/register-organization": "public",
    "POST /auth/seed": "public",
    "GET /case-timeline/{transfer_id}/timeline": "AEV",
    "GET /corrections/": "AEV",  # corrections with their reasons; lab records only for lab readers (FR2.46, 027)
    # The frozen embryo bank (migration 029): the lab keeps it; veterinarians thaw at the transfer (DEC-82).
    "GET /lists/{list_name}": "AEV",  # controlled lists: culture media, semen suppliers (FR2.12, migration 045)
    "GET /reported-figures/": "AEV",  # what client reports and summary sheets wrote (FR2.50, migration 046)
    "POST /lists/{list_name}": "AE",
    "PATCH /lists/{list_name}/{item_id}": "AE",
    "POST /lists/{list_name}/{item_id}/merge": "AE",  # merged media lots, one history (FR8.16)
    "GET /storage-locations/": "AE",
    "POST /storage-locations/": "AE",
    "POST /storage-locations/batch": "AE",  # a cane's next positions, all or none (DEC-179)
    "PUT /storage-locations/{location_id}": "AE",
    "DELETE /storage-locations/{location_id}": "AE",
    "GET /embryos/{embryo_id}/bank": "AEV",
    "GET /embryos/{embryo_id}/description": "AEV",  # from its own records, by its ID (FR6.20)
    "POST /embryos/{embryo_id}/freeze": "AE",  # DEC-180: the laboratory freezes
    "POST /embryos/{embryo_id}/moves": "AE",
    "POST /embryos/{embryo_id}/release": "AE",
    "GET /embryos/bank/summary": "AE",
    "GET /embryos/bank/counts": "AE",
    "POST /embryos/bank/counts": "AE",
    "POST /embryos/{embryo_id}/thaw": "AEV",
    # Consultation requests (FR1.25, migration 030): a prospective client asks; administrators handle them.
    "POST /consultations/": "W",
    "GET /consultations/inquiries": "A",  # visitors' questions (FR1.25, DEC-150)
    "GET /consultations/mine": "W",
    "GET /consultations/": "A",
    "PATCH /consultations/inquiries/{inquiry_id}": "A",
    "POST /consultations/inquiries/{inquiry_id}/client": "A",  # a lead made a client (DEC-171)
    "POST /consultations/inquiries/{inquiry_id}/link-client": "A",  # a lead from a registered client (DEC-206)
    "PATCH /consultations/{request_id}": "A",
    "DELETE /consultations/inquiries/{inquiry_id}": "A",  # deleted for good, after the screen asks (DEC-170)
    "DELETE /consultations/{request_id}": "A",
    "GET /cases/": "AEV",
    "GET /cases/{transfer_id}": "AEV",
    "GET /dashboard/ai-summary": "A",
    "GET /dashboard/alerts": "AEVR",
    "GET /dashboard/charts": "AR",
    "GET /dashboard/data-quality": "AR",
    "GET /dashboard/filters": "AEVR",
    "GET /dashboard/home": "AEVR",  # each role's home (FR7.11, DEC-107 step 12)
    "GET /dashboard/funnel": "AEVR",
    "GET /dashboard/kpis": "AEVR",
    "GET /dashboard/operations": "AEVR",
    "GET /dashboard/performance": "AEVR",
    "GET /dashboard/pipeline": "AEVR",
    "GET /dashboard/trends": "AEVR",
    # Clients (migration 023): staff read them, administrators keep them; contact details only for administrators.
    "GET /clients/": "AEV",
    "POST /clients/": "A",
    "GET /clients/{client_id}": "AEV",
    "PUT /clients/{client_id}": "A",
    "POST /clients/{client_id}/research-consent": "A",
    "GET /donors/": "AEV",
    "POST /donors/": "AE",
    "DELETE /donors/{donor_id}": "AE",
    "GET /donors/{donor_id}": "AEV",
    "PUT /donors/{donor_id}": "AE",
    "POST /donors/{donor_id}/status": "AE",
    "GET /donors/{donor_id}/status-history": "AEV",
    "POST /donors/{donor_id}/as-recipient": "AV",
    "GET /donors/{donor_id}/history": "AEV",
    "GET /embryos/": "AEV",
    "GET /embryos/codes": "AEV",  # every embryo's code by its number (DEC-188)
    "POST /embryos/": "AE",
    "DELETE /embryos/{embryo_id}": "AE",
    "GET /embryos/{embryo_id}": "AEV",
    "PUT /embryos/{embryo_id}": "AE",
    "POST /grade/embryo": "AE",
    "POST /grade/embryo/heatmap": "AE",  # the regions behind a kept answer (FR6.7; Phase 7g)
    "GET /grade/agreement": "AER",  # the grader beside the embryologist (FR6.18)
    "GET /grade/disagreements": "AE",
    "GET /grade/embryos": "AE",  # the grading page's embryo list, details from each record (owner, 9 December)
    "POST /grade/disagreements/{flag_id}/answer": "AE",
    "POST /grade/embryo/{embryo_id}": "AE",
    "GET /grade/embryo/{embryo_id}/assessments": "AEV",
    "GET /grade/model-info": "AEVR",
    "POST /grade/upload": "AE",
    "GET /health": "public",
    "GET /health/db": "A",
    "GET /health/ml": "A",
    "GET /health/readiness": "A",
    "POST /import/csv": "A",  # bulk import: administrators and data managers (FR2.26, migration 046; test_phase_4b.py)
    "POST /import/file": "A",
    "GET /import/reports": "A",
    "GET /import/reports/{intake_id}": "A",
    "POST /import/seed-from-disk": "A",
    "GET /intake/batches": "A",
    "POST /intake/batches/{batch_id}/commit": "A",
    "GET /intake/batches/{batch_id}/revisions": "A",
    "GET /intake/batches/{batch_id}/source": "A",
    "POST /intake/inspect": "A",
    "POST /intake/manual": "AEV",
    "POST /intake/preview": "A",
    "GET /intake/schema": "AEV",
    "POST /intake/read": "A",
    "GET /intake/template": "A",
    "GET /ivf-batches/": "AE",
    "POST /ivf-batches/": "AE",
    "DELETE /ivf-batches/{ivf_batch_id}": "AE",
    "GET /ivf-batches/{ivf_batch_id}": "AE",
    "PUT /ivf-batches/{ivf_batch_id}": "AE",
    "GET /lab/board": "AE",
    "GET /lab/donors/{donor_id}/summary": "AE",
    "POST /lab/embryos/{embryo_id}/observations": "AE",
    "PATCH /lab/embryos/{embryo_id}/status": "AE",
    "GET /lab/embryos/{embryo_id}/timeline": "AE",
    "GET /lab/inventory": "AE",
    "PATCH /lab/ivm-batches/{ivm_batch_id}": "AE",
    "PATCH /lab/observations/{observation_id}": "AE",
    "POST /lab/opu-sessions/{opu_id}/ivm-batches": "AE",
    "POST /lab/ivf-batches/{ivf_batch_id}/embryos": "AE",  # fresh embryos by hand (FR3.4, DEC-107 step 16)
    "PATCH /lab/opu-sessions/{opu_id}/oocyte-grades": "AE",
    "GET /lab/opu-sessions/{opu_id}/processing": "AE",
    "GET /laboratories/": "AEV",
    "POST /laboratories/": "A",
    "DELETE /laboratories/{laboratory_id}": "A",
    "GET /laboratories/{laboratory_id}": "AEV",
    "PUT /laboratories/{laboratory_id}": "A",
    "GET /laboratories/{laboratory_id}/usage": "AEV",
    # The literature: administrators and researchers (owner, 9 December; DEC-170); the papers are curated by administrators.
    "GET /literature/documents": "AR",
    "POST /literature/documents": "A",
    "POST /literature/query": "AR",
    "PUT /literature/documents/{document_id}/retraction": "A",  # a retracted paper answers nothing (FR9.16)
    "POST /literature/seed": "A",
    "GET /literature/status": "AR",
    "GET /metrics": "A",
    "GET /opu-sessions/": "AEV",  # DEC-178: the vet records the OPU, the lab reads it
    "POST /opu-sessions/": "AV",
    "DELETE /opu-sessions/{opu_id}": "AV",
    "GET /opu-sessions/{opu_id}": "AEV",
    "PUT /opu-sessions/{opu_id}": "AV",
    # Module 11, matching (DEC-152): the people who read records; the researcher and the viewer do not.
    "GET /matching/status": "AEV",
    "GET /matching/embryos": "AEV",
    "GET /matching/candidates": "AEV",
    "GET /matching/order/{order_id}": "AEV",
    "GET /matching/recommendations": "AEV",
    "POST /matching/recommendations": "AEV",
    "POST /matching/recommendations/{recommendation_id}/choice": "AEV",
    "GET /organizations/me": "AEVRW",
    "GET /organizations/{organization_id}/invitations": "A",
    "POST /organizations/{organization_id}/invitations": "A",
    "POST /organizations/{organization_id}/invitations/{invitation_id}/cancel": "A",
    "GET /organizations/{organization_id}/members": "A",
    "GET /predict/history": "AEV",
    "GET /predict/model-info": "AEVR",
    "GET /predict/performance": "AEVR",
    "GET /predict/monitoring": "AEVR",  # the model on the cases it was used for (FR2.46, FR5.21; Phase 4b)
    "POST /predict/pregnancy": "AEV",
    "GET /predict/transfer-inputs/{transfer_id}": "AEV",
    "POST /predict/form-inputs": "AEV",  # the new transfer form's estimate, before it is saved (FR5.6; Phase 4e)
    # SRS FR5.15, FR5.23 (Phase 7g, UC-22): the registry and the retrain requests.
    "GET /predict/models": "AR",
    "POST /predict/models/{model_version_id}/approve": "A",
    "POST /predict/models/{model_version_id}/serve": "A",
    "POST /predict/models/{model_version_id}/retire": "A",
    "GET /predict/retrain-requests": "AR",
    "POST /predict/retrain-requests/check": "A",
    "POST /predict/retrain-requests/{request_id}/acknowledge": "A",
    "PATCH /predict/{prediction_id}/outcome": "AV",
    "PATCH /predict/{prediction_id}/selection": "AV",
    "GET /protocol-logs/": "AEV",
    "POST /protocol-logs/": "AV",
    "DELETE /protocol-logs/{log_id}": "AV",
    "GET /protocol-logs/{log_id}": "AEV",
    "PUT /protocol-logs/{log_id}": "AV",
    "GET /protocols/": "AEV",
    "POST /protocols/": "AV",
    "DELETE /protocols/{protocol_id}": "AV",
    "GET /protocols/{protocol_id}": "AEV",
    "PUT /protocols/{protocol_id}": "AV",
    "GET /qc/anomalies": "AE",
    "POST /qc/alerts": "A",  # acknowledge (migration 031, FR8.6)
    "POST /qc/alerts/{alert_id}/resolve": "A",
    "GET /qc/charts": "AE",
    "POST /qc/run": "A",
    "GET /qc/summary": "AE",
    "GET /qc/lab": "AE",  # the laboratory's own rates (FR8.1; Phase 6)
    "GET /qc/runs": "AE",  # the runs kept (FR8.7; Phase 7f); /qc/technicians, unadjusted, is gone (FR7.27)
    "GET /recipients/": "AEV",
    "POST /recipients/": "AV",
    "DELETE /recipients/{recipient_id}": "AV",
    "GET /recipients/{recipient_id}": "AEV",
    "POST /recipients/{recipient_id}/status": "AV",
    "GET /recipients/{recipient_id}/status-history": "AEV",
    "POST /recipients/{recipient_id}/as-donor": "AE",
    "GET /recipients/{recipient_id}/history": "AEV",
    "PUT /recipients/{recipient_id}": "AV",
    "GET /reports/client/{client_id}": "A",  # the client report, PDF or CSV (FR10.14, DEC-107 step 8)
    "GET /reports/client/{client_id}/history": "A",  # orders, records, every report kept (FR10.15)
    "GET /reports/kept/{report_id}": "A",
    "POST /reports/kept/{report_id}/sent": "A",
    "GET /reports/order/{order_id}": "A",
    "GET /reports/datasets": "AEVR",
    "GET /reports/templates": "AEVR",
    "GET /reports/history": "AEVR",
    "GET /reports/research-export": "A",
    "GET /reports/export/{dataset}": "AEVR",
    "POST /reports/export-note": "AEVR",  # a screen's table export, recorded in the audit trail (FR10.3; Phase 4f)
    "GET /research/attribution": "AR",
    "GET /research/protocol-ladder": "AR",
    "GET /research/technicians": "AR",
    "GET /research/technician-protocol": "AR",
    "GET /research/bands": "AR",
    "GET /research/trends": "AR",
    "GET /research/completeness": "AR",
    "GET /research/donor-sire": "AR",
    "GET /research/outcome-factors": "AR",
    "GET /research/protocols": "AR",
    "GET /sires/": "AEV",
    "POST /sires/": "AE",
    "DELETE /sires/{sire_id}": "AE",
    "GET /sires/{sire_id}": "AEV",
    "PUT /sires/{sire_id}": "AE",
    "POST /sires/{sire_id}/status": "AE",
    "GET /sires/{sire_id}/status-history": "AEV",
    "GET /technicians/": "AEV",
    "POST /technicians/": "AV",
    "DELETE /technicians/{technician_id}": "AV",
    "GET /technicians/{technician_id}": "AEV",
    "PUT /technicians/{technician_id}": "AV",
    "POST /technicians/{technician_id}/same-person": "A",  # one history for a renamed operator (FR8.16)
    "GET /transfers/": "AEV",
    "POST /transfers/": "AV",
    "DELETE /transfers/{transfer_id}": "AV",
    "GET /transfers/{transfer_id}": "AEV",
    "GET /possible-reasons/": "AV",  # DEC-205: what stands out on transfers not ending in a pregnancy
    "GET /possible-reasons/{transfer_id}": "AV",
    "PUT /transfers/{transfer_id}": "AV",
    "GET /vet/board": "AEV",
    "PATCH /vet/calving/{calving_id}": "AV",
    "POST /vet/enrollments": "AV",
    "GET /vet/enrollments/{enrollment_id}": "AEV",
    "PATCH /vet/enrollments/{enrollment_id}": "AV",
    "POST /vet/enrollments/{enrollment_id}/treatments": "AV",
    "PATCH /vet/evaluations/{evaluation_id}": "AV",
    "DELETE /vet/pregnancy-checks/{check_id}": "AV",
    "PATCH /vet/pregnancy-checks/{check_id}": "AV",
    "DELETE /vet/protocol-steps/{step_id}": "AV",
    "PATCH /vet/protocol-steps/{step_id}": "AV",
    "GET /vet/protocols/{protocol_id}/steps": "AEV",
    "POST /vet/protocols/{protocol_id}/steps": "AV",
    "GET /vet/recipients/{recipient_id}/evaluations": "AEV",
    "POST /vet/recipients/{recipient_id}/evaluations": "AV",
    "GET /vet/retention": "AEV",
    "GET /vet/schedule": "AEV",
    # The veterinarian's worklist (FR4.12, FR4.21, DEC-107 step 10); inseminations in it only for their readers.
    "GET /vet/worklist": "AEV",
    "GET /notifications/checks": "AV",  # pregnancy checks due, for the bell of those who record them (DEC-170, DEC-197)
    "GET /notifications/orders": "AEV",  # client orders to start, for the bell (DEC-173)
    "GET /notifications/seen": "AEVR",  # what the person cleared from the bell (DEC-190); the researcher's bell too
    "PUT /notifications/seen": "AEVR",
    # Entering and correcting results on one page (owner, 25 November, DEC-146).
    "GET /vet/results": "AV",
    "POST /vet/results": "AV",
    # Planned transfers and the cycle's outcome (FR4.19, FR4.29, DEC-107 step 11).
    "GET /vet/planned-transfers": "AEV",
    "POST /vet/planned-transfers": "AV",
    "POST /vet/planned-transfers/{planned_id}/cancel": "AV",
    "POST /vet/enrollments/{enrollment_id}/end": "AV",
    "POST /vet/worklist/close-old": "AV",  # DEC-206: old overdue steps closed together
    "POST /vet/transfers/{transfer_id}/calving": "AV",
    "GET /vet/transfers/{transfer_id}/outcome-chain": "AEV",
    "GET /vet/transfers/{transfer_id}/pregnancy-checks": "AEV",
    "POST /vet/transfers/{transfer_id}/pregnancy-checks": "AV",
    "POST /vet/transfers/{transfer_id}/lost-to-follow-up": "AV",  # migration 033, FR4.20
    "DELETE /vet/transfers/{transfer_id}/lost-to-follow-up": "A",  # a correction (FR2.46)
    "GET /public/options": "public",  # whether sign-up is open (DEC-150)
    "GET /public/breeds": "public",  # the breed list's names for the Ask us form (DEC-178)
    "GET /public/results": "public",  # outsiders, totals only (FR7.30, SEC-17)
    "POST /public/inquiries": "public",  # a visitor's question, kept for administrators (FR1.25, DEC-150)
    "POST /public/track": "public",  # a client follows their order by its tracking ID (DEC-191)
    "POST /public/visit": "public",  # counts a visit, the page only (FR7.34)
    "GET /viewer/results": "AW",  # approved viewers; administrators preview it (FR7.31)
    "GET /inseminations/": "AV",  # artificial insemination (FR4.30–FR4.36, DEC-106)
    "GET /inseminations/rate": "AV",
    "GET /inseminations/{cycle_id}": "AV",
    "POST /inseminations/": "AV",
    "PATCH /inseminations/{cycle_id}": "AV",  # link a cycle to its client or farm later (FR2.52, FR4.30; Phase 4c)
    "POST /inseminations/{cycle_id}/calving": "AV",  # an insemination's calving or loss (FR4.32; Phase 4d)
    "POST /inseminations/{cycle_id}/checks": "AV",
    "POST /inseminations/{cycle_id}/treatments": "AV",
    "POST /inseminations/{cycle_id}/decision": "AV",
    # Client orders (FR2.53–FR2.58, DEC-107 step 6): progress and pairings for staff, writes and terms for admins.
    "GET /orders/": "AEV",
    "GET /orders/{order_id}": "AEV",
    "GET /orders/open-lines": "AEV",
    "POST /orders/": "A",
    "POST /orders/{order_id}/start": "A",
    "GET /orders/{order_id}/history": "AEV",
    "GET /orders/{order_id}/steps": "AEV",  # where each line stands (DEC-189)
    "POST /orders/{order_id}/tracking-code": "A",  # a new tracking ID for the client (DEC-191)
    "POST /orders/{order_id}/deliveries": "A",
    "POST /orders/{order_id}/deliveries/{delivery_id}/void": "A",
    "POST /orders/{order_id}/shortfall": "A",
    "POST /orders/{order_id}/leftover/discard": "AE",
    "POST /orders/{order_id}/leftover/told": "A",
    "PUT /orders/{order_id}": "A",
    "POST /orders/{order_id}/lines": "A",
    "PUT /orders/lines/{line_id}": "A",
    "DELETE /orders/lines/{line_id}": "A",
    "POST /orders/lines/{line_id}/transfers": "A",
    "DELETE /orders/lines/{line_id}/transfers/{transfer_id}": "A",
    "POST /orders/lines/{line_id}/inseminations": "A",
    "DELETE /orders/lines/{line_id}/inseminations/{cycle_id}": "A",
    "GET /review-flags/": "AV",  # the review queue (migration 032, FR2.48)
    "POST /review-flags/{flag_id}/answer": "AV",
    "POST /review-flags/{flag_id}/close": "A",
}


def _flat(items):
    """FastAPI wraps each included router; its effective routes are the real ones, prefix included. Since FastAPI
    0.169 a wrapper builds them only when asked (`effective_route_contexts()`); before it, `effective_candidates()`
    held them built. Every other test that walks the routes uses this one."""
    for route in items:
        if hasattr(route, "effective_route_contexts"):
            yield from (c for c in route.effective_route_contexts() if getattr(c, "dependant", None) is not None)
        elif hasattr(route, "effective_candidates"):
            yield from _flat(route.effective_candidates())
        elif hasattr(route, "dependant"):
            yield route


def _reach(dependant, role):
    """Whether a signed-in user with this stored role string passes every role check on the operation."""
    signed_in, allowed = False, True
    stack = [dependant]
    while stack:
        node = stack.pop()
        call = getattr(node, "call", None)
        if call is not None:
            name = getattr(call, "__name__", "")
            # session_user: logout names its session by the access token or, once that has expired, the cookie.
            signed_in = signed_in or name in ("get_current_user", "session_user")
            if name == "role_checker" and call.__closure__:
                roles = next((c.cell_contents for c in call.__closure__ if isinstance(c.cell_contents, tuple)), None)
                if roles is not None and role not in roles:
                    allowed = False
            # SRS FR2.26: by role alone only an administrator imports; a member of staff an administrator makes a
            # data manager does too (test_phase_4b.py).
            if name == "require_data_manager" and role not in ("admin", "organization_admin"):
                allowed = False
        stack.extend(node.dependencies)
    return signed_in, allowed


def _actual(role_names=tuple(CODES)):
    found = {}
    for route in _flat(app.routes):
        for method in sorted(set(route.methods) - {"HEAD", "OPTIONS"}):
            reached = [role for role in role_names if _reach(route.dependant, role) == (True, True)]
            public = not _reach(route.dependant, "admin")[0]
            found[f"{method} {route.path}"] = "public" if public else "".join(CODES[SYNONYMS.get(r, r)] for r in reached) or "-"
    return found


def test_every_operation_is_listed_with_the_roles_that_reach_it():
    actual = _actual()
    unlisted = sorted(set(actual) - set(ACCESS))
    gone = sorted(set(ACCESS) - set(actual))
    assert not unlisted, f"Decide who may use these operations, then list them in ACCESS: {unlisted}"
    assert not gone, f"These operations no longer exist; remove them from ACCESS: {gone}"
    differ = {op: {"listed": ACCESS[op], "actual": actual[op]} for op in ACCESS if ACCESS[op] != actual[op]}
    assert not differ, differ


def test_the_two_names_of_a_role_reach_the_same_operations():
    """organization_admin is admin (DEC-25), and "et team" is the imported data's word for veterinarian."""
    for synonym, role in SYNONYMS.items():
        assert _actual((synonym,)) == _actual((role,)), synonym


# Their own account only: see it, sign out, change its password (FR1.21); and their own consultation requests, which
# hold only what they wrote (FR1.25, migration 030).
VIEWER_MAY = {"POST /auth/logout", "GET /auth/me", "GET /organizations/me", "POST /auth/change-password",
              "POST /consultations/", "GET /consultations/mine",
              "GET /viewer/results"}


def test_viewers_reach_nothing_inside_the_programme():
    """DEC-21, SRS §2.3.2: an outsider never reaches a record, lab figure, comparison, AI tool or export."""
    assert {op for op, roles in ACCESS.items() if "W" in roles} == VIEWER_MAY


VET_IN_LAB = {"GET /embryos/", "GET /embryos/codes", "GET /embryos/{embryo_id}", "GET /grade/embryo/{embryo_id}/assessments", "GET /grade/model-info",
              # The thaw at the transfer, and the frozen embryo's bank record it reads (SRS §3.3, migration 029).
              "POST /embryos/{embryo_id}/thaw", "GET /embryos/{embryo_id}/bank",
              "GET /embryos/{embryo_id}/description"}


def test_veterinarians_do_no_lab_work():
    """DEC-82: a veterinarian chooses an embryo, sees its grade and thaws a frozen one for a transfer, and nothing else
    of the lab. The OPU is the veterinarian's own since DEC-178, so it is not in the lab's list here."""
    lab = ("/ivf-batches", "/lab/", "/qc/", "/grade/", "/embryos/")
    reached = {op for op, roles in ACCESS.items() if "V" in roles and op.split(" ", 1)[1].startswith(lab)}
    assert reached == VET_IN_LAB


def test_embryo_grading_runs_only_in_the_lab():
    for op in ("POST /grade/embryo", "POST /grade/embryo/heatmap", "POST /grade/upload", "POST /grade/embryo/{embryo_id}"):
        assert ACCESS[op] == "AE", op


ANALYSIS = {"GET /dashboard/charts", "GET /dashboard/data-quality"}


def test_programme_analytics_are_for_administrators_and_researchers():
    """DEC-24 and DEC-08: analytics, research views and comparisons are not for the lab, the field or outsiders."""
    for op, roles in ACCESS.items():
        path = op.split(" ", 1)[1]
        if op.startswith("GET ") and (path.startswith(("/analytics/", "/research/")) or op in ANALYSIS):
            assert roles == "AR", (op, roles)
    # Recomputing the analysis is a change, and the researcher changes nothing.
    assert ACCESS["POST /analytics/run"] == "A"


# Signing out and changing one's own password change no record; neither does asking the literature assistant, nor
# noting a table exported on a screen (an audit entry only, Phase 4f), nor clearing an item from one's own bell
# (bell_marks, DEC-190: the person's own marks, not audited).
RESEARCHER_WRITES = {"POST /auth/logout", "POST /auth/change-password", "POST /literature/query",
                     "POST /reports/export-note", "PUT /notifications/seen"}


# SRS §2.3.1, DEC-146 (owner, 25 November): the researcher reads analyses. Anything that returns a record, a name, the
# laboratory, quality control or a case's estimate is not theirs.
RESEARCHER_READS = (
    "/analytics/", "/research/", "/literature/", "/auth/", "/organizations/me",
    "/dashboard/", "/grade/agreement", "/grade/model-info", "/predict/model-info", "/predict/models", "/predict/monitoring",
    "/predict/performance", "/predict/retrain-requests", "/reports/datasets", "/reports/export/", "/reports/export-note",
    "/reports/history", "/reports/templates", "/notifications/seen")


def test_the_researcher_reads_analyses_and_no_record():
    reached = {op.split(" ", 1)[1] for op, roles in ACCESS.items() if "R" in roles}
    outside = sorted(p for p in reached if not p.startswith(RESEARCHER_READS))
    assert not outside, outside
    for path in ("/transfers/", "/recipients/", "/donors/", "/sires/", "/embryos/", "/cases/", "/clients/", "/orders/", "/laboratories/",
                 "/technicians/", "/opu-sessions/", "/ivf-batches/", "/lab/board", "/qc/anomalies", "/vet/worklist", "/inseminations/",
                 "/predict/history", "/dashboard/ai-summary", "/corrections/"):
        assert "R" not in ACCESS[f"GET {path}"], path


def test_researchers_change_no_record():
    """DEC-82: the researcher changes nothing."""
    writes = {op for op, roles in ACCESS.items() if not op.startswith("GET ") and "R" in roles}
    assert writes == RESEARCHER_WRITES


def test_only_sign_in_and_the_health_check_need_no_account():
    # An invitation link is opened by someone who has no account yet (FR1.19, PLAN step 2.5); the public results page
    # shows totals only (FR7.30, SEC-17; demo critical path item 3).
    assert {op for op, roles in ACCESS.items() if roles == "public"} == {
        "GET /public/options", "GET /public/breeds", "GET /public/results", "POST /public/inquiries", "POST /public/track", "POST /public/visit", "POST /auth/login", "POST /auth/refresh", "POST /auth/register", "POST /auth/register-organization",
        "POST /auth/seed", "POST /auth/google", "POST /auth/google/mock", "GET /health",
        "POST /auth/confirm-email", "POST /auth/forgot-password", "POST /auth/reset-password", "POST /auth/google/sign-up",
        "GET /auth/invitations/{token}", "POST /auth/invitations/{token}/accept",
    }


ROLES = ["admin", "organization_admin", "embryologist", "veterinarian", "et team", "researcher", "viewer"]


@pytest.fixture
def role_headers(client, db_session, admin_org_id):
    tokens = {}
    for role in ROLES:
        username = f"matrix_{role.replace(' ', '_')}"
        add_user(db_session, admin_org_id, username, role)
        tokens[role] = headers(login(client, username))
    return tokens


# A 503 that says a model is not installed is a controlled answer (REL-3), as in tests/e2e/test_endpoints.py: model
# files are not in git (PLAN 6.1), so a clean checkout such as CI has none.
CONTROLLED_UNAVAILABLE = {"/health/ml", "/predict/model-info"}

SIMPLE_READS = sorted(op.split(" ", 1)[1] for op, roles in ACCESS.items()
                      if op.startswith("GET ") and "{" not in op and roles != "public")

# A dashboard section a role's homepage leaves out entirely (DASHBOARD_SCOPE, FR7.11). The router admits the role, so
# ACCESS lists it; the endpoint itself answers 403.
WHOLE_SECTIONS = {"operations": "/dashboard/operations", "pipeline": "/dashboard/pipeline"}
REFUSED_INSIDE = {(path, CODES[role]) for role, scope in DASHBOARD_SCOPE.items()
                  for section, path in WHOLE_SECTIONS.items() if scope[section] == frozenset()}


def test_the_researcher_dashboard_has_no_daily_work():
    """Today's lab and field work (operations, pipeline) is for the people who do it, and the overview for admins."""
    assert REFUSED_INSIDE == {("/dashboard/operations", "R"), ("/dashboard/pipeline", "R")}


@pytest.mark.parametrize("role", ROLES)
def test_the_running_server_answers_each_role_as_listed(client, role_headers, role):
    """Every read without a path parameter, called as the role: 403 where the table says no, never 403 or a
    server error where it says yes."""
    code = CODES[SYNONYMS.get(role, role)]
    wrong = []
    for path in SIMPLE_READS:
        status = client.get(path, headers=role_headers[role]).status_code
        allowed = code in ACCESS[f"GET {path}"] and (path, code) not in REFUSED_INSIDE
        controlled = status == 503 and path in CONTROLLED_UNAVAILABLE
        if (allowed and (status == 403 or (status >= 500 and not controlled))) or (not allowed and status != 403):
            wrong.append((path, status))
    assert not wrong, wrong


def test_each_role_gets_its_own_dashboard(client, role_headers):
    """FR7.11: the lab sees the lab, the field sees transfers, analysis goes to researchers, everything to admins."""
    get = lambda role, path: client.get(path, headers=role_headers[role])

    vet = {k["key"] for k in get("veterinarian", "/dashboard/kpis").json()["kpis"]}
    assert vet <= {"transferable_embryos", "transfers_completed", "pregnancy_rate"}, vet
    lab = {k["key"] for k in get("embryologist", "/dashboard/kpis").json()["kpis"]}
    assert lab <= {"oocytes_recovered", "maturation_rate", "cleavage_rate", "blastocyst_rate"}, lab

    tiles = get("veterinarian", "/dashboard/operations").json()
    assert tiles["opu_sessions_today"] is None and tiles["pregnancy_checks_due"] is not None

    assert get("embryologist", "/dashboard/performance?dimension=donor").status_code == 403
    assert get("veterinarian", "/dashboard/performance?dimension=donor").status_code == 403
    assert get("researcher", "/dashboard/performance?dimension=donor").status_code == 200
    # A technician's unadjusted rate is on no dashboard (FR7.27, Phase 7e): app/services/comparisons.py.
    assert get("researcher", "/dashboard/performance?dimension=technician").status_code == 422
    assert get("researcher", "/dashboard/operations").status_code == 403
    assert get("researcher", "/dashboard/pipeline").status_code == 403
    assert get("embryologist", "/dashboard/trends?metric=pregnancy_rate").status_code == 403
    assert get("veterinarian", "/dashboard/trends?metric=pregnancy_rate").status_code == 200
    assert get("admin", "/dashboard/performance?dimension=donor").status_code == 200
