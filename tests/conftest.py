from __future__ import annotations

import pytest

from var_agent.domain.enums import IncidentCategory, IncidentSubtype
from var_agent.domain.models import Incident
from var_agent.retrieval.embeddings import HashingEmbedder
from var_agent.retrieval.retriever import LawRetriever


@pytest.fixture(scope="session")
def retriever() -> LawRetriever:
    """A LawRetriever backed by the deterministic HashingEmbedder — no
    network/model download required, and identical results across runs."""

    return LawRetriever(embedder=HashingEmbedder())


@pytest.fixture
def offside_incident() -> Incident:
    return Incident(
        match_minute=63,
        category=IncidentCategory.GOAL,
        subtype=IncidentSubtype.OFFSIDE,
        description="Striker runs through and scores from a defence-splitting pass.",
        on_field_decision="goal awarded",
        signals={"attacker_x": 87.5, "second_last_defender_x": 85.0, "attack_direction": "increasing"},
    )
