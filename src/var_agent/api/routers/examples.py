from __future__ import annotations

from fastapi import APIRouter

from var_agent.evaluation.dataset import EvalCase, load_eval_dataset

router = APIRouter(prefix="/examples", tags=["examples"])


@router.get("", response_model=list[EvalCase], summary="Labelled incidents from the eval set")
def list_examples() -> list[EvalCase]:
    return load_eval_dataset()
