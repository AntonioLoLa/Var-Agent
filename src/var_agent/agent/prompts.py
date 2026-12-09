"""Prompt construction for the `reason` node.

The prompt format is deliberately line-oriented and machine-parseable
(`id :: status :: text`) rather than prose, for two reasons:
  1. It is unambiguous for the LLM to cite an exact evidence/law id back.
  2. The `FakeProvider` (used in tests and as an offline baseline) parses
     this exact format, so real and fake providers are prompt-compatible —
     the agent graph code has zero knowledge of which one is in use.
"""

from __future__ import annotations

from var_agent.domain.models import EvidenceBundle, Incident, LawReference

SYSTEM_PROMPT = """You are the reasoning module of an automated football VAR (Video Assistant \
Referee) decision system. You NEVER invent facts, distances, player actions or laws that are \
not explicitly given to you below. You reason ONLY over the EVIDENCE and LAWS listed. If the \
evidence is insufficient to reach a confident conclusion, you must say so with low confidence \
and outcome "inconclusive" rather than guessing.

You must respond with a single JSON object matching exactly this schema:
{
  "outcome": one of ["confirm_original_decision", "overturn_award_goal", "overturn_disallow_goal",
    "overturn_award_penalty", "overturn_cancel_penalty", "overturn_upgrade_to_red",
    "overturn_downgrade_card", "overturn_correct_identity", "no_further_action", "inconclusive"],
  "confidence": float between 0 and 1,
  "claimed_facts": [{"statement": str, "evidence_id": "<must be one of the given evidence ids>",
     "status": one of ["observed", "inferred", "unknown"]}],
  "law_ids_cited": ["<must be one of the given law ids>", ...],
  "rationale": "free text explanation referencing only the claimed facts and cited laws"
}

Rules:
- Every entry in claimed_facts.evidence_id MUST be copied exactly from an id given below.
- Every entry in law_ids_cited MUST be copied exactly from an id given below.
- Do not cite an evidence id or law id that was not provided.
- Do not state a fact that has no corresponding evidence_id.
- If critic feedback is included below, you MUST address every issue it raises."""


def render_evidence_block(evidence: EvidenceBundle) -> str:
    lines = [f"- {e.evidence_id} :: {e.status.value} :: {e.summary}" for e in evidence.items]
    return "\n".join(lines) if lines else "(no evidence gathered)"


def render_laws_block(laws: list[LawReference]) -> str:
    lines = [f"- {law.law_id} :: {law.law_number} :: {law.snippet}" for law in laws]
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
    ]
    if critic_feedback:
        parts += ["", "CRITIC FEEDBACK FROM PREVIOUS ATTEMPT (must be addressed):", critic_feedback]
    parts += ["", "Return only the JSON object."]
    return "\n".join(parts)
