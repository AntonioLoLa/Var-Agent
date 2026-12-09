from __future__ import annotations

from var_agent.retrieval.retriever import LawRetriever
from var_agent.rules.laws_catalog import load_laws


def test_retrieve_returns_requested_count(retriever: LawRetriever):
    results = retriever.retrieve("deliberate handball inside the penalty area", top_k=3)
    assert len(results) == 3
    assert all(r.law_number.startswith("Law") for r in results)


def test_retrieve_with_tag_filter_only_returns_matching_laws(retriever: LawRetriever):
    results = retriever.retrieve(
        "offside position second-last defender", top_k=4, tag_filter="offside"
    )
    tags_by_id = {law.law_id: law.tags for law in load_laws()}
    assert results
    assert all("offside" in tags_by_id[r.law_id] for r in results)


def test_retrieve_scores_are_populated(retriever: LawRetriever):
    [top, *_rest] = retriever.retrieve("handball", top_k=1)
    assert isinstance(top.score, float)
