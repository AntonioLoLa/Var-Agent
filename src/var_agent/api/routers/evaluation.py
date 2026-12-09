from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException

from var_agent.evaluation.run_eval import EvalReport, latest_report

router = APIRouter(prefix="/eval", tags=["evaluation"])


@router.get(
    "/latest",
    response_model=EvalReport,
    summary="Latest saved evaluation report for a split",
    responses={404: {"description": "No report saved for this split"}},
)
def get_latest_report(split: Literal["dev", "test"] = "test") -> EvalReport:
    report = latest_report(split)
    if report is None:
        raise HTTPException(status_code=404, detail=f"No saved report for split '{split}'")
    return report
