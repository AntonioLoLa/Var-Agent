import json

import httpx

from var_agent.agent.graph import run_agent
from var_agent.llm.fake_provider import FakeProvider
from var_agent.llm.ollama_provider import OllamaProvider

NODES = ["classify_incident", "gather_evidence", "retrieve_laws", "reason", "critic", "finalize"]


def test_agent_run_emits_a_span_per_node_under_the_decision(spans, retriever, offside_incident):
    decision = run_agent(offside_incident, retriever, FakeProvider())

    finished = {s.name: s for s in spans.get_finished_spans()}
    root = finished["var_agent.decide"]
    for node in NODES:
        assert finished[f"agent.{node}"].parent.span_id == root.context.span_id
    assert root.attributes["var_agent.decision.outcome"] == decision.outcome.value
    assert root.attributes["var_agent.incident.subtype"] == "offside"
    assert finished["agent.critic"].attributes["var_agent.critic.passed"] is True
    assert finished["agent.gather_evidence"].attributes["var_agent.evidence.inferred"] == 1


def test_ollama_call_span_follows_genai_conventions(spans):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["format"] == {"type": "object"}
        assert body["options"]["num_ctx"] == 4096
        return httpx.Response(
            200,
            json={"message": {"content": "{}"}, "prompt_eval_count": 120, "eval_count": 30},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OllamaProvider(host="http://ollama", model="qwen2.5:7b", client=client, num_ctx=4096)
    assert provider.complete_json("s", "u", {"type": "object"}) == "{}"

    [span] = [s for s in spans.get_finished_spans() if s.name == "chat qwen2.5:7b"]
    assert span.attributes["gen_ai.provider.name"] == "ollama"
    assert span.attributes["gen_ai.request.model"] == "qwen2.5:7b"
    assert span.attributes["gen_ai.usage.input_tokens"] == 120
    assert span.attributes["gen_ai.usage.output_tokens"] == 30
