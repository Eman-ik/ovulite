"""Every configurable value, read from the running application (SRS MAINT-8; Phase 1 step 24).

The application keeps a record of its configurable values when it starts with values that differ from the last
record, so the running QA app has at least one. The list answers each value of SRS Appendix F.
"""
import pytest

pytestmark = pytest.mark.e2e


def test_maint_8_the_running_app_lists_its_values_and_kept_a_record_when_it_started(client, headers):
    body = client.get("/admin/configuration", headers=headers["admin"]).json()
    labels = {v["label"] for v in body["values"]}
    assert {"Failed sign-ins before lockout", "Lockout period", "Hold on a recipient recorded pregnant with no calving "
            "or loss"} <= labels
    assert body["changes"], "the start of the application keeps a record of its values"
    assert body["changes"][-1]["release"]  # the first record names the release that started
