from __future__ import annotations

from var_agent.retrieval.ifab import (
    Part,
    _slug,
    _windows,
    build_chunks,
    clean_lines,
    reflow,
    tags_for,
)

# Synthetic pages in the booklet's layout; no IFAB text is stored in the repo.
PART = Part(
    "law11",
    "Law 11",
    "Offside",
    1,
    2,
    noise=("Diagram label",),
    subheadings={"Offence": {"Special cases": "special"}},
)
PAGE_1 = """1Laws of the Game 2026/27  |  Law 11  |  Offside
 An opening sentence before any section.
1. Position
 A player is in position if:
•  the first condition holds and
•  the second condition holds
Diagram label
Offside"""
PAGE_2 = """2
2. Offence
 A player is penalised when
the action continues on the next line.
Special cases
 A special rule applies here."""


def pages() -> list[tuple[int, list[str]]]:
    return [(1, clean_lines(PAGE_1, PART)), (2, clean_lines(PAGE_2, PART))]


def test_clean_lines_drops_headers_page_numbers_footers_and_noise():
    lines = clean_lines(PAGE_1, PART)
    assert not any("Laws of the Game" in line for line in lines)
    assert "Diagram label" not in lines
    assert "Offside" not in lines
    assert clean_lines(PAGE_2, PART)[0] == "2. Offence"


def test_build_chunks_splits_sections_subheadings_and_introduction():
    chunks = {c.law_id: c for c in build_chunks(pages(), PART)}
    assert list(chunks) == [
        "law11_introduction",
        "law11_position",
        "law11_offence",
        "law11_special",
    ]
    assert chunks["law11_position"].page == 1
    assert chunks["law11_special"].page == 2
    assert chunks["law11_special"].title == "Offside — Offence — Special cases"
    assert chunks["law11_offence"].text == (
        "A player is penalised when the action continues on the next line."
    )


def test_reflow_keeps_bullets_and_numbered_points_on_their_own_lines():
    text = reflow(["Intro:", "•  first", "•  second", "1.  A point", "that continues", "2.  Next"])
    assert text.split("\n") == [
        "Intro:",
        "• first",
        "• second",
        "1. A point that continues",
        "2. Next",
    ]


def test_windows_keep_a_list_with_its_introduction():
    text = "\n".join(["a" * 30, "List:", "• one", "• two"])
    assert _windows(text, limit=40) == ["a" * 30, "List:\n• one\n• two"]


def test_tags_follow_law_id_prefixes():
    assert "offside" in tags_for("law11_offside_offence_2")
    assert "handball" in tags_for("law12_handling_1")
    assert "handball" not in tags_for("law12_dogso")
    assert tags_for("law3_team_captain") == []
    assert "identity_mistake" in tags_for("var_principles_1")


def test_slug_cuts_on_word_boundaries():
    assert _slug("Restart of play after fouls and misconduct") == "restart_of_play_after_fouls_and"
