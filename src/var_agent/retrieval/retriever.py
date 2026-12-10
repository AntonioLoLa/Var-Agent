"""RAG over the law corpus. The only way law text reaches the LLM."""

from __future__ import annotations

from pathlib import Path

from var_agent.domain.models import Incident, LawReference
from var_agent.retrieval.embeddings import Embedder, build_embedder
from var_agent.retrieval.index import VectorIndex, build_index
from var_agent.rules.laws_catalog import LawCorpus, LawEntry, load_corpus


class LawRetriever:
    def __init__(
        self,
        embedder: Embedder | None = None,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        corpus_path: Path | None = None,
        top_k: int = 6,
    ):
        self.top_k = top_k
        self.corpus: LawCorpus = load_corpus(corpus_path)
        self._laws: list[LawEntry] = list(self.corpus.entries)
        self._embedder: Embedder = embedder or build_embedder(model_name)
        corpus = [f"{law.title}. {law.text}" for law in self._laws]
        self._vectors = self._embedder.embed(corpus)
        self._index: VectorIndex = build_index(self._vectors)

    def retrieve(
        self, query: str, top_k: int = 4, tag_filter: str | None = None
    ) -> list[LawReference]:
        """`tag_filter` restricts candidates to laws tagged with the incident subtype.

        The search ranks the whole corpus, which is small, so the filter never drops a law
        that a top-k cut-off would have hidden.
        """
        query_vector = self._embedder.embed([query])[0]
        ranked = self._index.search(query_vector, top_k=len(self._laws))
        filtered = [
            (idx, score)
            for idx, score in ranked
            if not tag_filter or tag_filter in self._laws[idx].tags
        ]
        # A subtype with no tagged laws falls back to the plain ranking.
        return [self._reference(idx, score) for idx, score in (filtered or ranked)[:top_k]]

    def _reference(self, idx: int, score: float) -> LawReference:
        law = self._laws[idx]
        return LawReference(
            law_id=law.law_id,
            law_number=law.law_number,
            title=law.title,
            snippet=law.text,
            page=law.page,
            score=round(score, 4),
        )

    def retrieve_for_incident(
        self, incident: Incident, top_k: int | None = None
    ) -> list[LawReference]:
        query = f"{incident.subtype.value.replace('_', ' ')}: {incident.description}"
        return self.retrieve(query, top_k=top_k or self.top_k, tag_filter=incident.subtype.value)
