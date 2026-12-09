"""Loader for the local IFAB Laws of the Game knowledge base.

The knowledge base is a small, hand-curated JSON file (`data/laws/laws_of_the_game.json`)
of paraphrased law excerpts with stable ids. It is intentionally NOT the full
Laws of the Game text — this is a demonstration project, not a legal
reference — but every entry is tagged with the incident subtype(s) it applies
to and is what gets embedded and indexed for retrieval.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from var_agent.config import LAWS_DIR


@dataclass(frozen=True)
class LawEntry:
    law_id: str
    law_number: str
    title: str
    text: str
    tags: tuple[str, ...]


def _catalog_path() -> Path:
    return LAWS_DIR / "laws_of_the_game.json"


@lru_cache
def load_laws(path: Path | None = None) -> list[LawEntry]:
    path = path or _catalog_path()
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [
        LawEntry(
            law_id=item["law_id"],
            law_number=item["law_number"],
            title=item["title"],
            text=item["text"],
            tags=tuple(item.get("tags", [])),
        )
        for item in raw
    ]


def laws_for_tag(tag: str, path: Path | None = None) -> list[LawEntry]:
    return [law for law in load_laws(path) if tag in law.tags]
