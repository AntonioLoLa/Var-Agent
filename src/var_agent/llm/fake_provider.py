"""Deterministic offline stand-in for a real LLM.

`FakeProvider` is not a mock in the "unittest.mock" sense — it is a small,
genuinely deterministic rule-based text generator that parses the exact
prompt format produced by `agent/prompts.py` (see that module's docstring)
and returns schema-valid JSON. It exists so that:

  1. The full LangGraph agent (including the critic loop) can be unit tested
     without a running Ollama server — required for CI and for grading this
     project without any local infrastructure.
  2. `VAR_AGENT_LLM_PROVIDER=fake` gives users a way to try the whole system
     end-to-end (API, DB, trace, critic) before installing/pulling a model.
  3. It doubles as the "LLM-stub" baseline in the evaluation harness,
     contrasted against the real Ollama-backed agent (see `evaluation/baselines.py`).

Its football "reasoning" reuses the same keyword heuristic as the
`rule_only` evaluation baseline (`rules/heuristics.py`) — it is not meant to
be accurate, only consistent and inspectable.
"""

from __future__ import annotations

import json
import re

from var_agent.domain.enums import IncidentCategory
from var_agent.rules.heuristics import heuristic_outcome

_EVIDENCE_LINE = re.compile(r"^- (?P<id>\S+) :: (?P<status>\w+) :: (?P<summary>.*)$")
_LAW_LINE = re.compile(r"^- (?P<id>\S+) :: (?P<number>Law \d+) :: (?P<text>.*)$")


def _parse_header(user_prompt: str) -> dict[str, str]:
    header: dict[str, str] = {}
    for line in user_prompt.splitlines():
        if line.startswith("Category:"):
            header["category"] = line.split(":", 1)[1].strip()
        elif line.startswith("EVIDENCE"):
            break
    return header


def _parse_evidence(user_prompt: str) -> list[dict[str, str]]:
    items = []
    for line in user_prompt.splitlines():
        match = _EVIDENCE_LINE.match(line)
        if match:
            items.append(match.groupdict())
    return items


def _parse_laws(user_prompt: str) -> list[str]:
    return [m.group("id") for line in user_prompt.splitlines() if (m := _LAW_LINE.match(line))]


class FakeProvider:
    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        header = _parse_header(user_prompt)
        evidence = _parse_evidence(user_prompt)
        law_ids = _parse_laws(user_prompt)
        category = IncidentCategory(header["category"]) if header.get("category") else IncidentCategory.GOAL

        non_unknown_summaries = [e["summary"] for e in evidence if e["status"] != "unknown"]
        outcome, confidence = heuristic_outcome(non_unknown_summaries, category)

        claimed_facts = [
            {"statement": e["summary"], "evidence_id": e["id"], "status": e["status"]}
            for e in evidence
            if e["status"] != "unknown"
        ]

        rationale = (
            "Based on: " + "; ".join(non_unknown_summaries) + "."
            if non_unknown_summaries
            else "Insufficient evidence was available to reach a confident conclusion."
        )

        payload = {
            "outcome": outcome.value,
            "confidence": confidence,
            "claimed_facts": claimed_facts,
            "law_ids_cited": law_ids,
            "rationale": rationale,
        }
        return json.dumps(payload)
