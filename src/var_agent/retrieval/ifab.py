"""Build the law corpus from the official IFAB Laws of the Game PDF.

The booklet may not be reproduced without the IFAB's permission, so neither the PDF nor the
extracted text is committed: `var-agent laws` downloads the pinned edition and writes the
corpus under `data/laws/official/`, which git ignores.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import httpx

from var_agent.config import LAWS_DIR

logger = logging.getLogger(__name__)

EDITION = "IFAB Laws of the Game 2026/27"
PDF_URL = "https://downloads.theifab.com/downloads/laws-of-the-game-202627-single-pages?l=en"
PDF_SHA256 = "89398520b353c6d995a1bb2557c97dc3c5aa1712c1d3009589f580a5a23c6a7d"
OFFICIAL_DIR = LAWS_DIR / "official"
CORPUS_PATH = OFFICIAL_DIR / "corpus.json"
PDF_PATH = OFFICIAL_DIR / "laws-of-the-game-2026-27.pdf"

MAX_CHUNK_CHARS = 1400


@dataclass(frozen=True)
class Part:
    key: str
    number: str
    title: str
    first_page: int
    last_page: int
    # Short lines that are not text, e.g. the labels of the handball illustrations.
    noise: tuple[str, ...] = ()
    # Section title -> {sub-heading: id slug}; each sub-heading becomes its own chunk.
    subheadings: dict[str, dict[str, str]] = field(default_factory=dict)
    # Sections that do not survive text extraction, such as tables.
    skip: tuple[str, ...] = ()


# Page ranges from the 2026/27 table of contents; the sha256 pin keeps them in step.
PARTS: tuple[Part, ...] = (
    Part("law3", "Law 3", "The Players", 59, 66),
    Part("law5", "Law 5", "The Referee", 73, 84),
    Part("law9", "Law 9", "The Ball in and out of Play", 101, 102),
    Part("law11", "Law 11", "Offside", 109, 112),
    Part(
        "law12",
        "Law 12",
        "Fouls and Misconduct",
        115,
        130,
        noise=("No handball", "Handball"),
        subheadings={
            "Direct free kick": {"Handling the ball": "handling"},
            "Indirect free kick": {
                "Playing in a dangerous manner": "dangerous_play",
                "Impeding the progress of an opponent without contact": "impeding",
            },
            "Disciplinary action": {
                "Advantage": "advantage",
                "Cautionable offences": "cautions",
                "Cautions for unsporting behaviour": "unsporting_behaviour",
                "Celebration of a goal": "goal_celebration",
                "Delaying the restart of play": "delaying_restart",
                "Sending-off offences": "sending_off",
                "Denying a goal or an obvious goal-scoring opportunity (DOGSO)": "dogso",
                "Serious foul play": "serious_foul_play",
                "Violent conduct": "violent_conduct",
                "Team officials": "team_officials",
                "Offences where an object (or the ball) is thrown": "thrown_object",
            },
        },
    ),
    Part("law14", "Law 14", "The Penalty Kick", 135, 140, skip=("Summary table",)),
    Part(
        "var",
        "VAR protocol",
        "Video assistant referee (VAR) protocol",
        152,
        161,
        noise=(
            "Video",
            "assistant",
            "referee (VAR)",
            "protocol",
            "Protocol –",
            "principles, practicalities",
            "and procedures",
        ),
        subheadings={
            "Reviewable decisions/incidents": {
                "a. Goal/no goal": "goal",
                "b. Penalty kick/no penalty kick": "penalty",
                "c. Red cards": "red_card",
                "d. Mistaken identity (red or yellow card)": "mistaken_identity",
            },
            "Procedures": {
                "Original decision": "original_decision",
                "Check": "check",
                "Review": "review",
                "Final decision": "final_decision",
                "Match validity": "match_validity",
            },
        },
    ),
)

# Incident subtype -> the chunks that rule on it, as law_id prefixes. The VAR principles
# (a decision changes only on a 'clear and obvious error') apply to every review.
SUBTYPE_LAWS: dict[str, tuple[str, ...]] = {
    "offside": ("law11", "var_goal", "var_principles"),
    "handball": ("law12_handling", "var_goal", "var_penalty", "var_principles"),
    "handling_by_goalkeeper": (
        "law12_handling",
        "law12_dogso",
        "law12_sending_off",
        "var_principles",
    ),
    "denying_obvious_goalscoring_opportunity": (
        "law12_dogso",
        "law12_sending_off",
        "var_red_card",
        "var_principles",
    ),
    "serious_foul_play": (
        "law12_serious_foul_play",
        "law12_direct_free_kick",
        "var_red_card",
        "var_principles",
    ),
    "violent_conduct": (
        "law12_violent_conduct",
        "law12_sending_off",
        "var_red_card",
        "var_principles",
    ),
    "identity_mistake": ("var_mistaken_identity", "var_reviewable", "var_principles"),
    "foul_challenge": ("law12_direct_free_kick", "law14", "var_penalty", "var_principles"),
    "ball_out_of_play": ("law9", "var_goal", "var_principles"),
    "encroachment": ("law14", "var_goal", "var_principles"),
}

_HEADER = re.compile(r"^\d*\s*Laws of the Game \d{4}/\d{2}\s*\|.*$")
_PAGE_NUMBER = re.compile(r"^\d{1,3}$")
_SECTION = re.compile(r"^\d{1,2}\.\s+(\S.{0,58})$")
_BULLET = re.compile(r"^\s*•")
_ITEM = re.compile(r"^(\d{1,2}|[a-e])\.\s")


@dataclass
class Chunk:
    law_id: str
    law_number: str
    title: str
    text: str
    page: int
    tags: list[str] = field(default_factory=list)


@dataclass
class _Section:
    title: str
    page: int
    subheading: str | None = None
    slug: str | None = None
    lines: list[str] = field(default_factory=list)


def download_pdf(dest: Path = PDF_PATH, url: str = PDF_URL, sha256: str = PDF_SHA256) -> Path:
    if dest.exists() and _sha256(dest) == sha256:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    logger.info("Downloading %s from %s", EDITION, url)
    with httpx.stream("GET", url, follow_redirects=True, timeout=120.0) as response:
        response.raise_for_status()
        with dest.open("wb") as fh:
            for block in response.iter_bytes():
                fh.write(block)
    actual = _sha256(dest)
    if actual != sha256:
        dest.unlink()
        raise RuntimeError(
            f"Downloaded PDF has sha256 {actual}, expected {sha256}: the IFAB published a "
            "different file, so page ranges and headings need checking before updating the pin."
        )
    return dest


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def clean_lines(page_text: str, part: Part) -> list[str]:
    lines = []
    for raw in page_text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped or _HEADER.match(stripped) or _PAGE_NUMBER.match(stripped):
            continue
        # Footers repeat the law title; cover pages hold only "Law" and the number.
        if stripped in (part.title, "Law") or _normalise(stripped) in part.noise:
            continue
        lines.append(line)
    return lines


def split_sections(pages: list[tuple[int, list[str]]], part: Part) -> list[_Section]:
    # Text before the first numbered section, e.g. when a penalty kick is awarded.
    current = _Section(title="Introduction", page=part.first_page)
    sections: list[_Section] = [current]
    for page, lines in pages:
        for line in lines:
            stripped = _normalise(line)
            heading = _SECTION.match(stripped)
            if heading and not stripped.endswith((".", ",", ";", ":")):
                current = _Section(title=heading.group(1), page=page)
                sections.append(current)
                continue
            subs = part.subheadings.get(current.title, {})
            if stripped in subs:
                current = _Section(
                    title=current.title, page=page, subheading=stripped, slug=subs[stripped]
                )
                sections.append(current)
                continue
            current.lines.append(line)
    return [s for s in sections if s.title not in part.skip and reflow(s.lines)]


def reflow(lines: list[str]) -> str:
    """Join PDF lines into paragraphs, one bullet or numbered point per line."""
    paragraphs: list[str] = []
    for line in lines:
        stripped = _normalise(line)
        starts_paragraph = (
            _BULLET.match(line) is not None
            or _ITEM.match(stripped) is not None
            or line.startswith((" ", "*"))
            or (bool(paragraphs) and paragraphs[-1].endswith((".", ":")) and stripped[:1].isupper())
        )
        if not paragraphs or starts_paragraph:
            paragraphs.append(stripped)
        else:
            paragraphs[-1] = f"{paragraphs[-1]} {stripped}"
    return "\n".join(paragraphs).strip()


def _windows(text: str, limit: int = MAX_CHUNK_CHARS) -> list[str]:
    # A list stays with the sentence that introduces it.
    blocks: list[str] = []
    for paragraph in text.split("\n"):
        if blocks and paragraph.startswith("•") and len(blocks[-1]) < limit:
            blocks[-1] = f"{blocks[-1]}\n{paragraph}"
        else:
            blocks.append(paragraph)
    windows: list[str] = []
    current = ""
    for paragraph in blocks:
        if current and len(current) + len(paragraph) + 1 > limit:
            windows.append(current)
            current = paragraph
        else:
            current = f"{current}\n{paragraph}" if current else paragraph
    if current:
        windows.append(current)
    return windows


def _slug(title: str, max_len: int = 32) -> str:
    words = re.sub(r"[^a-z0-9]+", " ", title.lower()).split()
    slug = ""
    for word in words:
        if slug and len(slug) + len(word) + 1 > max_len:
            break
        slug = f"{slug}_{word}" if slug else word
    return slug


def build_chunks(pages: list[tuple[int, list[str]]], part: Part) -> list[Chunk]:
    chunks: list[Chunk] = []
    for section in split_sections(pages, part):
        base = f"{part.key}_{section.slug or _slug(section.title)}"
        heading = " — ".join(h for h in (section.title, section.subheading) if h)
        windows = _windows(reflow(section.lines))
        for i, window in enumerate(windows, start=1):
            many = len(windows) > 1
            law_id = f"{base}_{i}" if many else base
            chunks.append(
                Chunk(
                    law_id=law_id,
                    law_number=part.number,
                    title=f"{part.title} — {heading}" + (f" ({i}/{len(windows)})" if many else ""),
                    text=window,
                    page=section.page,
                    tags=tags_for(law_id),
                )
            )
    return chunks


def tags_for(law_id: str) -> list[str]:
    return [
        subtype
        for subtype, prefixes in SUBTYPE_LAWS.items()
        if any(law_id == p or law_id.startswith(f"{p}_") for p in prefixes)
    ]


def extract_pages(pdf_path: Path, part: Part) -> list[tuple[int, list[str]]]:
    from pypdf import PdfReader

    reader = PdfReader(pdf_path)
    return [
        (n, clean_lines(reader.pages[n - 1].extract_text() or "", part))
        for n in range(part.first_page, part.last_page + 1)
    ]


def build_corpus(pdf_path: Path = PDF_PATH, out_path: Path = CORPUS_PATH) -> list[Chunk]:
    chunks = [c for part in PARTS for c in build_chunks(extract_pages(pdf_path, part), part)]
    ids = [c.law_id for c in chunks]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise RuntimeError(f"Duplicate chunk ids: {duplicates}")
    missing = [s for s in SUBTYPE_LAWS if not any(s in c.tags for c in chunks)]
    if missing:
        raise RuntimeError(f"No chunk is tagged for {missing}: check the headings.")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "source": EDITION,
        "url": PDF_URL,
        "sha256": PDF_SHA256,
        "entries": [asdict(c) for c in chunks],
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return chunks
