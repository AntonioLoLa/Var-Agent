"""Evaluation harness entry point.

Runs three zero-LLM baselines plus the full VAR Agent (whatever LLM provider
is configured, with automatic fallback to `FakeProvider` if Ollama is
unreachable — see `llm/factory.py`) over the synthetic dataset in
`data/eval/cases.jsonl`, and prints an accuracy comparison table.

This directly satisfies the project's "evaluation can be run locally" and
"baselines can be compared" requirements without any external eval platform.
"""

from __future__ import annotations

from pathlib import Path

from var_agent.agent.graph import run_agent
from var_agent.config import get_settings
from var_agent.evaluation.baselines import (
    majority_class_baseline,
    random_baseline,
    rule_only_baseline,
)
from var_agent.evaluation.dataset import EvalCase, load_eval_dataset
from var_agent.evaluation.metrics import EvalResult, format_report, score
from var_agent.llm.factory import build_llm_provider
from var_agent.retrieval.retriever import LawRetriever


def run_evaluation(dataset_path: Path | None = None, include_agent: bool = True) -> list[EvalResult]:
    cases: list[EvalCase] = load_eval_dataset(dataset_path)
    if not cases:
        raise ValueError("Evaluation dataset is empty")

    results: list[EvalResult] = []

    majority = majority_class_baseline(cases)
    results.append(score(cases, "baseline/majority_class", [majority(c.incident) for c in cases]))

    rand = random_baseline()
    results.append(score(cases, "baseline/random", [rand(c.incident) for c in cases]))

    results.append(
        score(cases, "baseline/rule_only (no LLM/RAG/critic)", [rule_only_baseline(c.incident) for c in cases])
    )

    if include_agent:
        settings = get_settings()
        retriever = LawRetriever(model_name=settings.embedding_model)
        llm = build_llm_provider(settings)
        decisions = [
            run_agent(c.incident, retriever, llm, max_revisions=settings.max_revisions) for c in cases
        ]
        results.append(
            score(
                cases,
                f"var_agent (llm={type(llm).__name__})",
                [d.outcome for d in decisions],
                confidences=[d.confidence for d in decisions],
                critic_passed=[d.critic_report.passed for d in decisions],
            )
        )

    return results


def main() -> None:
    results = run_evaluation()
    print(format_report(results))


if __name__ == "__main__":
    main()
