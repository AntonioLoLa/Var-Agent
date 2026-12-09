from __future__ import annotations

from pathlib import Path

import pytest

from var_agent.domain.enums import IncidentCategory, IncidentSubtype
from var_agent.domain.models import Incident
from var_agent.retrieval.embeddings import HashingEmbedder
from var_agent.retrieval.retriever import LawRetriever

_TESTS_DIR = Path(__file__).parent


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    # The marker follows the folder, so a new test file can't forget it.
    for item in items:
        layer = item.path.relative_to(_TESTS_DIR).parts[0]
        if layer in ("unit", "integration"):
            item.add_marker(layer)


@pytest.fixture(scope="session")
def retriever() -> LawRetriever:

    return LawRetriever(embedder=HashingEmbedder())


@pytest.fixture
def offside_incident() -> Incident:
    return Incident(
        match_minute=63,
        category=IncidentCategory.GOAL,
        subtype=IncidentSubtype.OFFSIDE,
        description="Striker runs through and scores from a defence-splitting pass.",
        on_field_decision="goal awarded",
        signals={
            "attacker_x": 87.5,
            "second_last_defender_x": 85.0,
            "attack_direction": "increasing",
        },
    )
