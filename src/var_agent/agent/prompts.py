"""Prompts for the `reason` node.

Evidence and laws are rendered as `id :: status :: text` lines so ids can be cited
verbatim. `FakeProvider` parses the same format.
"""

from __future__ import annotations

from var_agent.domain.enums import DecisionOutcome, IncidentCategory, allowed_outcomes
from var_agent.domain.models import DraftReasoning, EvidenceBundle, Incident, LawReference
from var_agent.llm.base import JsonSchema

SYSTEM_PROMPT = """You are the reasoning module of a football VAR (Video Assistant Referee) \
system. You decide whether the referee's on-field decision must change, using ONLY the EVIDENCE \
and LAWS given to you. Never invent facts, distances, player actions or laws.

How to read the evidence:
- "inferred" evidence was computed by deterministic tools from tracking data. Treat it as fact: \
do not second-guess margins or checklist results.
- "observed" evidence is ground truth from the footage and the incident report.
- "unknown" evidence marks data that is missing.

Decide in this order:
1. Using the evidence and the laws, work out what the correct decision is.
2. Compare it with the OnFieldDecision.
   - Same decision: answer "confirm_original_decision". The referee was right.
   - Different decision, clearly shown by the evidence: answer the overturn outcome that \
corrects the on-field decision.
   - The evidence contradicts itself: there is no clear and obvious error, so answer \
"confirm_original_decision".
3. Answer "inconclusive" only when the evidence needed to decide is missing.

Write the rationale first, then the claimed facts and the cited laws. Then state the \
correct_decision in a few words and whether the on-field decision matches it \
(on_field_correct). Only then give the outcome and a confidence between 0 and 1 that reflects how strongly the evidence supports the outcome. \
Every evidence_id and law id you cite must be copied exactly from the lists below. If critic \
feedback is included, address every issue it raises."""

OUTCOME_MEANINGS: dict[DecisionOutcome, str] = {
    DecisionOutcome.CONFIRM_ORIGINAL_DECISION: "the on-field decision stands",
    DecisionOutcome.OVERTURN_AWARD_GOAL: "a goal ruled out on the field must be awarded",
    DecisionOutcome.OVERTURN_DISALLOW_GOAL: "a goal given on the field must be cancelled",
    DecisionOutcome.OVERTURN_AWARD_PENALTY: "no penalty was given, but one must be awarded",
    DecisionOutcome.OVERTURN_CANCEL_PENALTY: "a penalty was given, but it must be cancelled",
    DecisionOutcome.OVERTURN_UPGRADE_TO_RED: "no card or a yellow was shown, but it is a red card",
    DecisionOutcome.OVERTURN_DOWNGRADE_CARD: "a red card was shown, but it is at most a yellow",
    DecisionOutcome.OVERTURN_CORRECT_IDENTITY: "the wrong player was sanctioned",
    DecisionOutcome.NO_FURTHER_ACTION: "no action needed",
    DecisionOutcome.INCONCLUSIVE: "the evidence needed to decide is missing",
}


def render_outcomes_block(category: IncidentCategory) -> str:
    return "\n".join(f"- {o.value}: {OUTCOME_MEANINGS[o]}" for o in allowed_outcomes(category))


def draft_json_schema(
    category: IncidentCategory, evidence: EvidenceBundle, laws: list[LawReference]
) -> JsonSchema:
    """DraftReasoning's schema narrowed to this incident, for constrained decoding."""
    schema = DraftReasoning.model_json_schema()
    props = schema["properties"]
    props["outcome"] = {"type": "string", "enum": [o.value for o in allowed_outcomes(category)]}
    props["on_field_correct"] = {"type": "boolean"}

    evidence_ids = [e.evidence_id for e in evidence.items]
    if evidence_ids:
        schema["$defs"]["ClaimedFact"]["properties"]["evidence_id"] = {
            "type": "string",
            "enum": evidence_ids,
        }
    else:
        props["claimed_facts"]["maxItems"] = 0

    law_ids = [law.law_id for law in laws]
    if law_ids:
        props["law_ids_cited"]["items"] = {"type": "string", "enum": law_ids}
    else:
        props["law_ids_cited"]["maxItems"] = 0

    # The grammar emits keys in this order: reason first, answer last.
    order = [
        "rationale",
        "claimed_facts",
        "law_ids_cited",
        "correct_decision",
        "on_field_correct",
        "outcome",
        "confidence",
    ]
    schema["properties"] = {key: props[key] for key in order}
    schema["required"] = order
    return schema


def render_evidence_block(evidence: EvidenceBundle) -> str:
    lines = [
        f"- {e.evidence_id} :: {e.status.value} :: {e.summary}"
        + (f" ({e.detail})" if e.detail else "")
        for e in evidence.items
    ]
    return "\n".join(lines) if lines else "(no evidence gathered)"


def render_laws_block(laws: list[LawReference]) -> str:
    # One line per law: the id format is parsed back, so the excerpt's own lines are joined.
    lines = [
        f"- {law.law_id} :: {law.law_number} :: {' '.join(law.snippet.split())}" for law in laws
    ]
    return "\n".join(lines) if lines else "(no laws retrieved)"


def build_reasoning_prompt(
    incident: Incident,
    evidence: EvidenceBundle,
    laws: list[LawReference],
    critic_feedback: str | None = None,
) -> str:
    parts = [
        f"Category: {incident.category.value}",
        f"Subtype: {incident.subtype.value}",
        f"MatchMinute: {incident.match_minute}",
        f"OnFieldDecision: {incident.on_field_decision}",
        f"Description: {incident.description}",
        "",
        "EVIDENCE (id :: status :: summary):",
        render_evidence_block(evidence),
        "",
        "LAWS (id :: number :: text):",
        render_laws_block(laws),
        "",
        "ALLOWED OUTCOMES:",
        render_outcomes_block(incident.category),
    ]
    if critic_feedback:
        parts += ["", "CRITIC FEEDBACK FROM PREVIOUS ATTEMPT (must be addressed):", critic_feedback]
    parts += ["", "Return only the JSON object."]
    return "\n".join(parts)
