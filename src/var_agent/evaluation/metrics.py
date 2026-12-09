from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass, field

from var_agent.domain.enums import DecisionOutcome
from var_agent.domain.models import ApiModel
from var_agent.evaluation.dataset import EvalCase


def is_overturn(outcome: DecisionOutcome | None) -> bool:
    return outcome is not None and outcome.value.startswith("overturn_")


@dataclass
class CaseResult:
    case: EvalCase
    predicted: DecisionOutcome | None  # None when the method raised
    confidence: float | None = None
    critic_passed: bool | None = None
    revisions: int | None = None
    latency_s: float | None = None
    cited_law_ids: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def correct(self) -> bool:
        return self.predicted == self.case.expected_outcome


class EvalSummary(ApiModel):
    method: str
    n: int
    accuracy: float
    macro_f1: float
    # A VAR that intervenes wrongly is worse than one that misses: track both separately.
    wrong_overturn_rate: float
    missed_overturn_rate: float
    inconclusive_rate: float
    error_rate: float
    by_tag: dict[str, tuple[int, int]]
    avg_confidence: float | None = None
    ece: float | None = None
    critic_pass_rate: float | None = None
    avg_revisions: float | None = None
    citation_recall: float | None = None
    latency_p50: float | None = None
    latency_p95: float | None = None


def macro_f1(truth: list[DecisionOutcome], predicted: list[DecisionOutcome | None]) -> float:
    scores = []
    for label in set(truth):
        tp = sum(t == label and p == label for t, p in zip(truth, predicted, strict=True))
        fp = sum(t != label and p == label for t, p in zip(truth, predicted, strict=True))
        fn = sum(t == label and p != label for t, p in zip(truth, predicted, strict=True))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        scores.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    return sum(scores) / len(scores) if scores else 0.0


def expected_calibration_error(
    confidences: list[float], correct: list[bool], bins: int = 5
) -> float:
    total = len(confidences)
    ece = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, c in enumerate(confidences) if lo <= c < hi or (b == bins - 1 and c == 1.0)]
        if not idx:
            continue
        accuracy = sum(correct[i] for i in idx) / len(idx)
        confidence = sum(confidences[i] for i in idx) / len(idx)
        ece += len(idx) / total * abs(accuracy - confidence)
    return ece


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    k = (len(ordered) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def _rate(flags: list[bool]) -> float:
    return sum(flags) / len(flags) if flags else 0.0


def summarize(method: str, results: list[CaseResult]) -> EvalSummary:
    if not results:
        raise ValueError("no results to summarize")
    truth = [r.case.expected_outcome for r in results]
    predicted = [r.predicted for r in results]

    by_tag: dict[str, list[bool]] = defaultdict(list)
    for r in results:
        for tag in r.case.tags:
            by_tag[tag].append(r.correct)

    not_overturn = [r for r in results if not is_overturn(r.case.expected_outcome)]
    overturn = [r for r in results if is_overturn(r.case.expected_outcome)]
    scored = [r for r in results if r.confidence is not None]
    with_laws = [r for r in results if r.case.expected_law_ids and r.predicted is not None]
    latencies = [r.latency_s for r in results if r.latency_s is not None]

    return EvalSummary(
        method=method,
        n=len(results),
        accuracy=_rate([r.correct for r in results]),
        macro_f1=macro_f1(truth, predicted),
        wrong_overturn_rate=_rate([is_overturn(r.predicted) for r in not_overturn]),
        missed_overturn_rate=_rate([not is_overturn(r.predicted) for r in overturn]),
        inconclusive_rate=_rate([r.predicted == DecisionOutcome.INCONCLUSIVE for r in results]),
        error_rate=_rate([r.error is not None for r in results]),
        by_tag={tag: (sum(flags), len(flags)) for tag, flags in sorted(by_tag.items())},
        avg_confidence=(
            statistics.fmean(r.confidence for r in scored if r.confidence is not None)
            if scored
            else None
        ),
        ece=(
            expected_calibration_error(
                [r.confidence for r in scored if r.confidence is not None],
                [r.correct for r in scored],
            )
            if scored
            else None
        ),
        critic_pass_rate=(
            _rate([bool(r.critic_passed) for r in results if r.critic_passed is not None])
            if any(r.critic_passed is not None for r in results)
            else None
        ),
        avg_revisions=(
            statistics.fmean(r.revisions for r in results if r.revisions is not None)
            if any(r.revisions is not None for r in results)
            else None
        ),
        citation_recall=(
            statistics.fmean(
                len(set(r.case.expected_law_ids) & set(r.cited_law_ids))
                / len(r.case.expected_law_ids)
                for r in with_laws
            )
            if with_laws and scored
            else None
        ),
        latency_p50=percentile(latencies, 0.5) if latencies else None,
        latency_p95=percentile(latencies, 0.95) if latencies else None,
    )


def retrieval_recall(cases: list[EvalCase], retrieved: list[list[str]]) -> float:
    """Share of expected law ids found among the retrieved ones (macro over cases)."""
    pairs = [(c, r) for c, r in zip(cases, retrieved, strict=True) if c.expected_law_ids]
    if not pairs:
        return 0.0
    return statistics.fmean(
        len(set(c.expected_law_ids) & set(r)) / len(c.expected_law_ids) for c, r in pairs
    )


def _fmt(value: float | None, pct: bool = False) -> str:
    if value is None:
        return "-"
    return f"{value:.0%}" if pct else f"{value:.2f}"


def format_report(summaries: list[EvalSummary]) -> str:
    header = (
        "| method | n | accuracy | macro-F1 | wrong overturn | missed overturn | inconclusive "
        "| errors | avg conf | ECE | critic pass | revisions | citation recall | p50 s | p95 s |"
    )
    lines = [header, "|" + "---|" * (header.count("|") - 1)]
    for s in summaries:
        lines.append(
            f"| {s.method} | {s.n} | {_fmt(s.accuracy, True)} | {_fmt(s.macro_f1)} "
            f"| {_fmt(s.wrong_overturn_rate, True)} | {_fmt(s.missed_overturn_rate, True)} "
            f"| {_fmt(s.inconclusive_rate, True)} | {_fmt(s.error_rate, True)} "
            f"| {_fmt(s.avg_confidence)} | {_fmt(s.ece)} | {_fmt(s.critic_pass_rate, True)} "
            f"| {_fmt(s.avg_revisions)} | {_fmt(s.citation_recall, True)} "
            f"| {_fmt(s.latency_p50)} | {_fmt(s.latency_p95)} |"
        )
    return "\n".join(lines)


def format_tag_report(summaries: list[EvalSummary]) -> str:
    tags = sorted({tag for s in summaries for tag in s.by_tag})
    lines = ["| tag | " + " | ".join(s.method for s in summaries) + " |"]
    lines.append("|---|" + "---|" * len(summaries))
    for tag in tags:
        cells = []
        for s in summaries:
            ok, n = s.by_tag.get(tag, (0, 0))
            cells.append(f"{ok}/{n}" if n else "-")
        lines.append(f"| {tag} | " + " | ".join(cells) + " |")
    return "\n".join(lines)
