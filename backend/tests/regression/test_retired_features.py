"""Regression: features the SRS removed stay removed (FR11.1, FR6.13; DEC-07).

The general agent API ran background watchdogs and read clinical records through a surface no requirement asks for. The
similar-image search needed a model of its own and was low value. "Similar cases" on a transfer's case page and in a
pregnancy prediction are different features, built from transfer records, and stay.
"""
import importlib.util
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("method,path", [
    ("post", "/api/autonomous-agent/query"),
    ("get", "/api/autonomous-agent/upcoming-et-records"),
    ("get", "/api/autonomous-agent/vector-search"),
    ("post", "/api/autonomous-agent/diagnose/prediction"),
    ("get", "/api/autonomous-agent/diagnostics/low-confidence"),
    ("get", "/api/autonomous-agent/watchdog/status"),
    ("post", "/api/autonomous-agent/watchdog/start"),
    ("post", "/api/autonomous-agent/research/discover"),
    ("post", "/grade/similar-cases"),
])
def test_retired_routes_are_gone(client, auth_headers, method, path):
    assert getattr(client, method)(path, headers=auth_headers).status_code == 404


@pytest.mark.parametrize("module", ["app.autonomous_agent", "ml.grading.similarity", "ml.grading.build_index"])
def test_retired_code_is_gone(module):
    assert importlib.util.find_spec(module) is None


@pytest.mark.parametrize("name", ["PredictionAssistantChatbox.tsx", "IntelligenceFeed.tsx"])
def test_the_screens_for_them_are_gone(name):
    """The floating "Ovulite Assistant" assembled canned text in the browser and presented it as a chat."""
    assert not (REPO / "frontend" / "src" / "components" / name).exists()


def test_the_agent_packages_are_no_longer_installed():
    assert not (REPO / "backend" / "autonomous_agent_requirements.txt").exists()
    assert "autonomous_agent" not in (REPO / "backend" / "Dockerfile").read_text()
