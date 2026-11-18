"""One version for the release (demo critical path step 17, DEC-107): the API's description, /health and the
frontend's package say the same. Before: 0.1.0 in two places and 0.5.0 in the third."""
import json
from pathlib import Path

from app.main import app
from app.version import VERSION

FRONTEND = Path(__file__).resolve().parents[3] / "frontend"


def test_the_api_and_health_say_the_release(client):
    assert app.version == VERSION
    assert client.get("/health").json()["version"] == VERSION


def test_the_frontend_package_says_the_same():
    assert json.loads((FRONTEND / "package.json").read_text(encoding="utf-8"))["version"] == VERSION
    lock = json.loads((FRONTEND / "package-lock.json").read_text(encoding="utf-8"))
    assert lock["version"] == VERSION and lock["packages"][""]["version"] == VERSION
