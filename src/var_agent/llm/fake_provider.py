"""Deterministic offline LLM stand-in for tests, CI and demos.

Parses the prompt format from `agent/prompts.py` and answers with valid JSON.
"""

from __future__ import annotations

import json
import re

from var_agent.domain.enums import IncidentCategory
from var_agent.llm.base import JsonSchema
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
    def complete_json(
        self,
        system_prompt: str,  # noqa: ARG002
        user_prompt: str,
        json_schema: JsonSchema | None = None,  # noqa: ARG002
    ) -> str:
        header = _parse_header(user_prompt)
        evidence = _parse_evidence(user_prompt)
        law_ids = _parse_laws(user_prompt)
        category = (
            IncidentCategory(header["category"])
            if header.get("category")
            else IncidentCategory.GOAL
        )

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
