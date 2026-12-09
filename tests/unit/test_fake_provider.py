from __future__ import annotations

import json

from var_agent.agent.prompts import SYSTEM_PROMPT, build_reasoning_prompt
from var_agent.domain.enums import EvidenceSource, FactStatus
from var_agent.domain.models import DraftReasoning, EvidenceBundle, EvidenceItem, LawReference
from var_agent.llm.fake_provider import FakeProvider


def _offside_evidence(offside: bool) -> EvidenceBundle:
    summary = "Offside margin computed as +2.50 pitch-units (beyond the second-last defender)"
    if not offside:
        summary = "Offside margin computed as -2.00 pitch-units (level with or behind the second-last defender)"
    return EvidenceBundle(
        items=[
            EvidenceItem(
                evidence_id="ev_abcdef012345",
                source=EvidenceSource.DETERMINISTIC_TOOL,
                status=FactStatus.INFERRED,
                summary=summary,
            )
        ]
    )


def test_fake_provider_returns_valid_json_schema(offside_incident):
    evidence = _offside_evidence(offside=True)
    laws = [
        LawReference(law_id="law11_offside_offense", law_number="Law 11", title="t", snippet="s")
    ]
    prompt = build_reasoning_prompt(offside_incident, evidence, laws)

    raw = FakeProvider().complete_json(SYSTEM_PROMPT, prompt)
    draft = DraftReasoning.model_validate_json(raw)
    assert draft.outcome.value == "overturn_disallow_goal"
    assert draft.claimed_facts[0].evidence_id == "ev_abcdef012345"
    assert draft.law_ids_cited == ["law11_offside_offense"]


def test_fake_provider_confirms_when_no_offense_evidence(offside_incident):
    evidence = _offside_evidence(offside=False)
    prompt = build_reasoning_prompt(offside_incident, evidence, [])
    raw = FakeProvider().complete_json(SYSTEM_PROMPT, prompt)
    draft = DraftReasoning.model_validate_json(raw)
    assert draft.outcome.value == "confirm_original_decision"


def test_fake_provider_is_inconclusive_with_no_evidence(offside_incident):
    prompt = build_reasoning_prompt(offside_incident, EvidenceBundle(), [])
    raw = FakeProvider().complete_json(SYSTEM_PROMPT, prompt)
    draft = DraftReasoning.model_validate_json(raw)
    assert draft.outcome.value == "inconclusive"
    assert draft.confidence < 0.5


def test_fake_provider_output_is_deterministic(offside_incident):
    evidence = _offside_evidence(offside=True)
    prompt = build_reasoning_prompt(offside_incident, evidence, [])
    provider = FakeProvider()
    first = provider.complete_json(SYSTEM_PROMPT, prompt)
    second = provider.complete_json(SYSTEM_PROMPT, prompt)
    assert json.loads(first) == json.loads(second)
