"""Law retrieval: the RAG layer of VAR Agent.

`LawRetriever` embeds the local law catalog once (in-memory, on first use)
and answers `retrieve(query, top_k)` with `LawReference`s carrying the exact
snippet text and a similarity score. This is the *only* way law text enters
the agent's context — the LLM is never asked to recall a law from its own
training data, precisely because that can't be grounded or cited.
"""

from __future__ import annotations

from var_agent.domain.models import LawReference
from var_agent.retrieval.embeddings import Embedder, build_embedder
from var_agent.retrieval.index import VectorIndex, build_index
from var_agent.rules.laws_catalog import LawEntry, load_laws


class LawRetriever:
    def __init__(self, embedder: Embedder | None = None, model_name: str = "sentence-transformers/all-MiniLM-L6-v2"):
        self._laws: list[LawEntry] = load_laws()
        self._embedder: Embedder = embedder or build_embedder(model_name)
        corpus = [f"{law.title}. {law.text}" for law in self._laws]
        self._vectors = self._embedder.embed(corpus)
        self._index: VectorIndex = build_index(self._vectors)

    def retrieve(self, query: str, top_k: int = 4, tag_filter: str | None = None) -> list[LawReference]:
        """Semantic search over the law corpus.

        If `tag_filter` is given, restricts the candidate pool to laws tagged
        with that incident subtype before ranking — this keeps retrieval
        precise even with a tiny corpus and a weak fallback embedder.
        """

        query_vector = self._embedder.embed([query])[0]
        results = self._index.search(query_vector, top_k=max(top_k * 3, top_k))

        references: list[LawReference] = []
        for idx, score in results:
            law = self._laws[idx]
            if tag_filter and tag_filter not in law.tags:
                continue
            references.append(
                LawReference(
                    law_id=law.law_id,
                    law_number=law.law_number,
                    title=law.title,
                    snippet=law.text,
                    score=round(score, 4),
                )
            )
            if len(references) >= top_k:
                break

        if not references:
            # tag filter over-constrained the tiny corpus — fall back to unfiltered top_k
            for idx, score in results[:top_k]:
                law = self._laws[idx]
                references.append(
                    LawReference(
                        law_id=law.law_id,
                        law_number=law.law_number,
                        title=law.title,
                        snippet=law.text,
                        score=round(score, 4),
                    )
                )
        return references
