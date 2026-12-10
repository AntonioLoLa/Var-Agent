"""API tests with FakeProvider and a temporary SQLite database."""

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
        "signals": {
            "attacker_x": 87.5,
            "second_last_defender_x": 85.0,
            "attack_direction": "increasing",
        },
    }


def test_health_endpoint(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["laws_indexed"] > 0
    assert body["law_corpus"] == "Curated paraphrases (fallback)"
    # The fake provider is configured, so Ollama is not probed.
    assert body["ollama_server_up"] is None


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
    response = client.post(
        "/api/incidents/analyze", json={"description": "missing required fields"}
    )
    assert response.status_code == 422


def test_responses_carry_the_trace_id(client: TestClient):
    response = client.get("/api/incidents")
    assert len(response.headers["X-Trace-Id"]) == 32


def test_examples_are_the_labelled_eval_cases(client: TestClient):
    examples = client.get("/api/examples").json()
    assert len(examples) >= 50
    assert {"case_id", "split", "tags", "expected_outcome", "incident"} <= examples[0].keys()


def test_latest_eval_report_round_trip(client: TestClient, tmp_path, monkeypatch, retriever):
    from var_agent.config import Settings
    from var_agent.evaluation import run_eval

    monkeypatch.setattr(run_eval, "RESULTS_DIR", tmp_path)
    assert client.get("/api/eval/latest?split=dev").status_code == 404

    run = run_eval.run_evaluation(
        split="dev", models=["fake"], settings=Settings(llm_provider="fake"), retriever=retriever
    )
    run_eval.save_run(run, tmp_path)
    report = client.get("/api/eval/latest?split=dev").json()
    assert [s["method"] for s in report["summaries"]][-1] == "agent/fake"
    assert len(report["cases"]["agent/fake"]) == report["summaries"][0]["n"]
