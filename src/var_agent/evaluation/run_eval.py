from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from var_agent.agent.graph import run_agent
from var_agent.agent.prompts import SYSTEM_PROMPT
from var_agent.config import EVAL_DIR, Settings, get_settings
from var_agent.domain.enums import DecisionOutcome
from var_agent.domain.models import ApiModel, Decision
from var_agent.evaluation.baselines import (
    Predictor,
    majority_class_baseline,
    random_baseline,
    rule_only_baseline,
)
from var_agent.evaluation.dataset import EvalCase, default_dataset_path, load_eval_dataset
from var_agent.evaluation.metrics import (
    CaseResult,
    EvalSummary,
    format_report,
    format_tag_report,
    retrieval_recall,
    summarize,
)
from var_agent.llm.base import LLMProvider
from var_agent.llm.fake_provider import FakeProvider
from var_agent.llm.ollama_provider import OllamaProvider
from var_agent.retrieval.retriever import LawRetriever
from var_agent.rules.laws_catalog import CURATED_SOURCE

RESULTS_DIR = EVAL_DIR / "results"


@dataclass
class EvalRun:
    split: str | None
    dataset_sha: str
    prompt_sha: str
    law_corpus: str
    retrieval_top_k: int
    retrieval_recall: float
    results: dict[str, list[CaseResult]]
    summaries: list[EvalSummary]
    started_at: datetime


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:10]


def build_eval_provider(model: str, settings: Settings) -> LLMProvider:
    """Unlike the app, never fall back to the stub: a report must name the model it measured."""
    if model == "fake":
        return FakeProvider()
    provider = OllamaProvider(
        host=settings.ollama_host, model=model, num_ctx=settings.ollama_num_ctx
    )
    status = provider.status()
    if not status.server_up:
        raise RuntimeError(f"Ollama is not reachable at {settings.ollama_host}")
    if not status.model_available:
        raise RuntimeError(f"model {model!r} is not pulled (available: {status.available_models})")
    return provider


def _run_baseline(cases: list[EvalCase], predict: Predictor) -> list[CaseResult]:
    return [CaseResult(case=c, predicted=predict(c.incident)) for c in cases]


def _run_agent(
    cases: list[EvalCase], retriever: LawRetriever, llm: LLMProvider, settings: Settings
) -> list[CaseResult]:
    results = []
    for case in cases:
        start = time.perf_counter()
        try:
            decision: Decision = run_agent(
                case.incident, retriever, llm, max_revisions=settings.max_revisions
            )
        except Exception as exc:  # noqa: BLE001
            results.append(
                CaseResult(
                    case=case,
                    predicted=None,
                    latency_s=time.perf_counter() - start,
                    error=f"{type(exc).__name__}: {exc}",
                )
            )
            continue
        results.append(
            CaseResult(
                case=case,
                predicted=decision.outcome,
                confidence=decision.confidence,
                critic_passed=decision.critic_report.passed,
                revisions=decision.revisions,
                latency_s=time.perf_counter() - start,
                cited_law_ids=[law.law_id for law in decision.law_references],
            )
        )
    return results


def run_evaluation(
    split: str | None = "test",
    models: list[str] | None = None,
    dataset_path: Path | None = None,
    settings: Settings | None = None,
    retriever: LawRetriever | None = None,
) -> EvalRun:
    settings = settings or get_settings()
    path = dataset_path or default_dataset_path()
    cases = load_eval_dataset(path, split=split)
    if not cases:
        raise ValueError(f"no eval cases for split={split!r}")
    started_at = datetime.now(UTC)

    # Fit the majority class on dev so the test score doesn't peek at test labels.
    fit_cases = load_eval_dataset(path, split="dev") if split == "test" else cases
    results: dict[str, list[CaseResult]] = {
        "baseline/majority_class": _run_baseline(cases, majority_class_baseline(fit_cases)),
        "baseline/random": _run_baseline(cases, random_baseline()),
        "baseline/rule_only": _run_baseline(cases, rule_only_baseline),
    }

    retriever = retriever or LawRetriever(
        model_name=settings.embedding_model, top_k=settings.retrieval_top_k
    )
    for model in models or []:
        llm = build_eval_provider(model, settings)
        results[f"agent/{model}"] = _run_agent(cases, retriever, llm, settings)

    retrieved = [[law.law_id for law in retriever.retrieve_for_incident(c.incident)] for c in cases]
    return EvalRun(
        split=split,
        dataset_sha=_sha(path.read_text(encoding="utf-8")),
        prompt_sha=_sha(SYSTEM_PROMPT),
        law_corpus=retriever.corpus.source,
        retrieval_top_k=retriever.top_k,
        retrieval_recall=retrieval_recall(cases, retrieved),
        results=results,
        summaries=[summarize(method, rows) for method, rows in results.items()],
        started_at=started_at,
    )


def render_markdown(run: EvalRun) -> str:
    lines = [
        f"# Eval {run.started_at:%Y-%m-%d %H:%M} UTC",
        "",
        f"- split: `{run.split or 'all'}` ({run.summaries[0].n} cases)",
        f"- dataset sha: `{run.dataset_sha}`, system prompt sha: `{run.prompt_sha}`",
        f"- law corpus: {run.law_corpus}",
        f"- law retrieval recall@{run.retrieval_top_k}: {run.retrieval_recall:.0%}",
        "",
        "## Summary",
        "",
        format_report(run.summaries),
        "",
        "## Accuracy by tag",
        "",
        format_tag_report(run.summaries),
    ]
    for method, rows in run.results.items():
        if not method.startswith("agent/"):
            continue
        misses = [r for r in rows if not r.correct]
        lines += ["", f"## Misses: {method}", ""]
        if not misses:
            lines.append("None.")
            continue
        lines += [
            "| case | expected | predicted | conf | critic | error |",
            "|---|---|---|---|---|---|",
        ]
        for r in misses:
            predicted = r.predicted.value if r.predicted else "-"
            conf = f"{r.confidence:.2f}" if r.confidence is not None else "-"
            lines.append(
                f"| {r.case.case_id} | {r.case.expected_outcome.value} | {predicted} | {conf} "
                f"| {r.critic_passed} | {r.error or ''} |"
            )
    return "\n".join(lines) + "\n"


class CaseRecord(ApiModel):
    case_id: str
    tags: list[str]
    expected: DecisionOutcome
    predicted: DecisionOutcome | None
    confidence: float | None
    critic_passed: bool | None
    revisions: int | None
    latency_s: float | None
    cited_law_ids: list[str]
    error: str | None


class EvalReport(ApiModel):
    """What `--save` writes as JSON and the API serves."""

    split: str | None
    started_at: datetime
    dataset_sha: str
    prompt_sha: str
    # Reports saved before the official corpus existed were scored on the paraphrases.
    law_corpus: str = CURATED_SOURCE
    retrieval_top_k: int = 4
    retrieval_recall: float
    summaries: list[EvalSummary]
    cases: dict[str, list[CaseRecord]]


def to_report(run: EvalRun) -> EvalReport:
    return EvalReport(
        split=run.split,
        started_at=run.started_at,
        dataset_sha=run.dataset_sha,
        prompt_sha=run.prompt_sha,
        law_corpus=run.law_corpus,
        retrieval_top_k=run.retrieval_top_k,
        retrieval_recall=run.retrieval_recall,
        summaries=run.summaries,
        cases={
            method: [
                CaseRecord(
                    case_id=r.case.case_id,
                    tags=r.case.tags,
                    expected=r.case.expected_outcome,
                    predicted=r.predicted,
                    confidence=r.confidence,
                    critic_passed=r.critic_passed,
                    revisions=r.revisions,
                    latency_s=r.latency_s,
                    cited_law_ids=r.cited_law_ids,
                    error=r.error,
                )
                for r in rows
            ]
            for method, rows in run.results.items()
        },
    )


def save_run(run: EvalRun, directory: Path = RESULTS_DIR) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    stem = f"{run.started_at:%Y%m%d-%H%M}-{run.split or 'all'}"
    report = directory / f"{stem}.md"
    report.write_text(render_markdown(run), encoding="utf-8")
    (directory / f"{stem}.json").write_text(
        to_report(run).model_dump_json(indent=2), encoding="utf-8"
    )
    return report


def latest_report(split: str | None, directory: Path | None = None) -> EvalReport | None:
    """Newest saved report for `split`. Files from before this format are skipped."""
    for path in sorted((directory or RESULTS_DIR).glob("*.json"), reverse=True):
        try:
            report = EvalReport.model_validate_json(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if report.split == split:
            return report
    return None
