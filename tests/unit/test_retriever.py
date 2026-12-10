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


def test_tag_filter_ranks_the_whole_corpus(tmp_path):
    import json

    from var_agent.retrieval.embeddings import HashingEmbedder

    entries = [
        {"law_id": f"law1_x{i}", "law_number": "Law 1", "title": "Pitch", "text": "pitch lines"}
        for i in range(12)
    ] + [
        {"law_id": "law9_out", "law_number": "Law 9", "title": "Out", "text": "z", "tags": ["out"]}
    ]
    path = tmp_path / "corpus.json"
    path.write_text(json.dumps({"source": "Test edition", "entries": entries}))

    retriever = LawRetriever(embedder=HashingEmbedder(), corpus_path=path)
    assert retriever.corpus.official and retriever.corpus.source == "Test edition"
    # The only tagged law ranks last for this query; a top-k cut-off before filtering loses it.
    [only] = retriever.retrieve("pitch lines", top_k=4, tag_filter="out")
    assert only.law_id == "law9_out"
    assert len(retriever.retrieve("pitch lines", top_k=4, tag_filter="missing")) == 4
