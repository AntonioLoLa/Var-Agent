"""JSONL eval dataset: one labelled incident per line."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

from var_agent.config import EVAL_DIR
from var_agent.domain.enums import DecisionOutcome
from var_agent.domain.models import Incident


class EvalCase(BaseModel):
    case_id: str
    incident: Incident
    expected_outcome: DecisionOutcome
    notes: str = ""


def default_dataset_path() -> Path:
    return EVAL_DIR / "cases.jsonl"


def load_eval_dataset(path: Path | None = None) -> list[EvalCase]:
    path = path or default_dataset_path()
    cases: list[EvalCase] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        cases.append(EvalCase.model_validate_json(line))
    return cases
