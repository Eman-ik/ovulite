"""Every read endpoint, for every role: no server errors (REL-3, REL-5, SEC-18)."""
import pytest

pytestmark = pytest.mark.e2e

# A 503 that says a model or service is not installed is a controlled answer (REL-3), not a failure. Model files are not
# in git (PLAN 6.1), so a clean checkout such as CI has no pregnancy model. tests/regression/test_errors_name_no_internals.py
# checks that these messages name no internals.
CONTROLLED_UNAVAILABLE = {"/health/ml", "/predict/model-info"}


@pytest.mark.parametrize("role", ["admin", "embryologist", "veterinarian", "researcher", "viewer"])
def test_no_read_endpoint_fails_with_a_server_error(client, headers, read_endpoints, role):
    failures = {}
    for path in read_endpoints:
        status = client.get(path, headers=headers[role]).status_code
        if status >= 500 and not (status == 503 and path in CONTROLLED_UNAVAILABLE):
            failures[path] = status
    assert failures == {}
