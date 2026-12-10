"""The law corpus: the official IFAB text when it has been built, otherwise the curated fallback.

`var-agent laws` builds `data/laws/official/corpus.json` from the IFAB PDF. The curated file,
`data/laws/laws_of_the_game.json`, holds short paraphrases: it keeps tests and a fresh clone
working without the download, and is never used for evaluation.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from var_agent.config import LAWS_DIR, get_settings

logger = logging.getLogger(__name__)

OFFICIAL_CORPUS = LAWS_DIR / "official" / "corpus.json"
CURATED_CORPUS = LAWS_DIR / "laws_of_the_game.json"
CURATED_SOURCE = "Curated paraphrases (fallback)"


@dataclass(frozen=True)
class LawEntry:
    law_id: str
    law_number: str
    title: str
    text: str
    tags: tuple[str, ...]
    page: int | None = None


@dataclass(frozen=True)
class LawCorpus:
    source: str
    official: bool
    entries: tuple[LawEntry, ...]


def corpus_path(choice: str | None = None) -> Path:
    choice = choice or get_settings().law_corpus
    if choice == "curated":
        return CURATED_CORPUS
    if choice == "official" or OFFICIAL_CORPUS.exists():
        return OFFICIAL_CORPUS
    logger.warning(
        "Official IFAB corpus not built (run `make laws`): using the curated paraphrases."
    )
    return CURATED_CORPUS


@lru_cache
def load_corpus(path: Path | None = None) -> LawCorpus:
    path = path or corpus_path()
    if not path.exists():
        raise FileNotFoundError(f"{path} does not exist: run `make laws` to build it.")
    raw = json.loads(path.read_text(encoding="utf-8"))
    # The curated file is a bare list; the official one carries its provenance.
    items = raw["entries"] if isinstance(raw, dict) else raw
    entries = tuple(
        LawEntry(
            law_id=item["law_id"],
            law_number=item["law_number"],
            title=item["title"],
            text=item["text"],
            tags=tuple(item.get("tags", [])),
            page=item.get("page"),
        )
        for item in items
    )
    if isinstance(raw, dict):
        return LawCorpus(source=raw["source"], official=True, entries=entries)
    return LawCorpus(source=CURATED_SOURCE, official=False, entries=entries)


def load_laws(path: Path | None = None) -> list[LawEntry]:
    return list(load_corpus(path).entries)
