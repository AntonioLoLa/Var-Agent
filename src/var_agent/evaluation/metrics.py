from __future__ import annotations

from dataclasses import dataclass

from var_agent.domain.enums import DecisionOutcome
from var_agent.evaluation.dataset import EvalCase


@dataclass
class EvalResult:
    method: str
    n: int
    correct: int
    accuracy: float
    avg_confidence: float | None = None
    critic_pass_rate: float | None = None
    per_case: list[tuple[str, DecisionOutcome, DecisionOutcome, bool]] | None = None


def score(
    cases: list[EvalCase],
    method: str,
    predictions: list[DecisionOutcome],
    confidences: list[float] | None = None,
    critic_passed: list[bool] | None = None,
) -> EvalResult:
    if len(predictions) != len(cases):
        raise ValueError("predictions must have one entry per eval case")

    per_case = [
        (case.case_id, case.expected_outcome, pred, case.expected_outcome == pred)
        for case, pred in zip(cases, predictions, strict=True)
    ]
    correct = sum(1 for *_rest, is_correct in per_case if is_correct)
    n = len(cases)

    return EvalResult(
        method=method,
        n=n,
        correct=correct,
        accuracy=correct / n if n else 0.0,
        avg_confidence=(sum(confidences) / len(confidences)) if confidences else None,
        critic_pass_rate=(sum(critic_passed) / len(critic_passed)) if critic_passed else None,
        per_case=per_case,
    )


def format_report(results: list[EvalResult]) -> str:
    lines = [
        f"{'method':<28} {'accuracy':>10} {'correct/n':>10} {'avg_conf':>10} {'critic_pass':>12}"
    ]
    lines.append("-" * len(lines[0]))
    for r in results:
        conf = f"{r.avg_confidence:.2f}" if r.avg_confidence is not None else "-"
        cpr = f"{r.critic_pass_rate:.2f}" if r.critic_pass_rate is not None else "-"
        lines.append(
            f"{r.method:<28} {r.accuracy:>10.2%} {f'{r.correct}/{r.n}':>10} {conf:>10} {cpr:>12}"
        )
    return "\n".join(lines)
