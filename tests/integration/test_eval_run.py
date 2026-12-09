import pytest

from var_agent.config import Settings
from var_agent.evaluation.run_eval import build_eval_provider, render_markdown, run_evaluation


def test_run_evaluation_with_fake_agent(retriever):
    run = run_evaluation(
        split="dev", models=["fake"], settings=Settings(llm_provider="fake"), retriever=retriever
    )
    methods = [s.method for s in run.summaries]
    assert methods == [
        "baseline/majority_class",
        "baseline/random",
        "baseline/rule_only",
        "agent/fake",
    ]
    agent = run.summaries[-1]
    assert agent.error_rate == 0.0
    assert agent.critic_pass_rate is not None
    assert 0.0 <= run.retrieval_recall <= 1.0
    assert "## Misses: agent/fake" in render_markdown(run)


def test_eval_refuses_to_fall_back_when_ollama_is_down():
    settings = Settings(ollama_host="http://127.0.0.1:9")
    with pytest.raises(RuntimeError, match="not reachable"):
        build_eval_provider("llama3.2:3b", settings)
