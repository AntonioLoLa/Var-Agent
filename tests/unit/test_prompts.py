from var_agent.agent.prompts import build_reasoning_prompt, draft_json_schema
from var_agent.domain.enums import EvidenceSource, FactStatus, IncidentCategory
from var_agent.domain.models import EvidenceBundle, EvidenceItem, LawReference

EVIDENCE = EvidenceBundle(
    items=[
        EvidenceItem(
            evidence_id="ev_1",
            source=EvidenceSource.DETERMINISTIC_TOOL,
            status=FactStatus.INFERRED,
            summary="s",
        )
    ]
)
LAWS = [LawReference(law_id="law12_dogso", law_number="Law 12", title="t", snippet="x")]


def test_schema_only_allows_the_category_outcomes():
    schema = draft_json_schema(IncidentCategory.DIRECT_RED_CARD, EVIDENCE, LAWS)
    assert schema["properties"]["outcome"]["enum"] == [
        "confirm_original_decision",
        "overturn_upgrade_to_red",
        "overturn_downgrade_card",
        "inconclusive",
    ]


def test_schema_only_allows_given_ids():
    schema = draft_json_schema(IncidentCategory.GOAL, EVIDENCE, LAWS)
    assert schema["$defs"]["ClaimedFact"]["properties"]["evidence_id"]["enum"] == ["ev_1"]
    assert schema["properties"]["law_ids_cited"]["items"]["enum"] == ["law12_dogso"]


def test_schema_forbids_citations_when_nothing_was_given():
    schema = draft_json_schema(IncidentCategory.GOAL, EvidenceBundle(), [])
    assert schema["properties"]["claimed_facts"]["maxItems"] == 0
    assert schema["properties"]["law_ids_cited"]["maxItems"] == 0


def test_schema_puts_the_rationale_before_the_answer():
    schema = draft_json_schema(IncidentCategory.GOAL, EVIDENCE, LAWS)
    keys = list(schema["properties"])
    assert keys.index("rationale") < keys.index("outcome")


def test_prompt_lists_allowed_outcomes(offside_incident):
    prompt = build_reasoning_prompt(offside_incident, EVIDENCE, LAWS)
    assert "- overturn_disallow_goal:" in prompt
    assert "overturn_upgrade_to_red" not in prompt


def test_law_excerpts_render_on_one_line():
    from var_agent.agent.prompts import render_laws_block
    from var_agent.domain.models import LawReference

    law = LawReference(
        law_id="law11_x", law_number="Law 11", title="t", snippet="Intro:\n• one\n• two"
    )
    assert render_laws_block([law]) == "- law11_x :: Law 11 :: Intro: • one • two"
