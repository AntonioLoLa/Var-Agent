"""API integration tests via FastAPI's TestClient.

Uses `VAR_AGENT_LLM_PROVIDER=fake` and a temp-file SQLite database so the
suite never touches the developer's real `data/var_agent.db` and never
requires Ollama to be running.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from var_agent.config import get_settings


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setenv("VAR_AGENT_LLM_PROVIDER", "fake")
    monkeypatch.setenv("VAR_AGENT_DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    get_settings.cache_clear()

    from var_agent.api.app import create_app

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()


def _offside_incident_payload() -> dict:
    return {
        "match_minute": 63,
        "category": "goal",
        "subtype": "offside",
        "description": "Striker runs through and scores.",
        "on_field_decision": "goal awarded",
        "signals": {"attacker_x": 87.5, "second_last_defender_x": 85.0, "attack_direction": "increasing"},
    }


def test_health_endpoint(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["laws_indexed"] > 0


def test_analyze_incident_returns_grounded_decision(client: TestClient):
    response = client.post("/api/incidents/analyze", json=_offside_incident_payload())
    assert response.status_code == 200
    decision = response.json()
    assert decision["outcome"] == "overturn_disallow_goal"
    assert decision["critic_report"]["passed"] is True
    assert decision["evidence_used"]
    assert decision["trace"]


def test_analyze_then_list_then_get_by_id(client: TestClient):
    analyze_response = client.post("/api/incidents/analyze", json=_offside_incident_payload())
    decision_id = analyze_response.json()["decision_id"]

    list_response = client.get("/api/incidents")
    assert list_response.status_code == 200
    assert any(item["decision_id"] == decision_id for item in list_response.json())

    get_response = client.get(f"/api/incidents/{decision_id}")
    assert get_response.status_code == 200
    assert get_response.json()["decision_id"] == decision_id


def test_get_unknown_decision_returns_404(client: TestClient):
    response = client.get("/api/incidents/does-not-exist")
    assert response.status_code == 404


def test_invalid_incident_payload_returns_422(client: TestClient):
    response = client.post("/api/incidents/analyze", json={"description": "missing required fields"})
    assert response.status_code == 422
