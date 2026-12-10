import pytest

from throughline.domain.segmentation import (
    normalize_whitespace,
    split_blocks,
    split_sentences,
    strip_bullet,
)


def test_splits_on_sentence_punctuation() -> None:
    assert split_sentences("One idea. Another idea! A question? Done.") == [
        "One idea.",
        "Another idea!",
        "A question?",
        "Done.",
    ]


@pytest.mark.parametrize(
    "text",
    [
        "Dr. Smith measured it at 3.5 degrees.",
        "We tested many cities, e.g. Paris and Delhi.",
        "Revenue grew in the U.S. market last year.",
        "Ask J. Smith about it.",
    ],
)
def test_does_not_split_abbreviations_or_decimals(text: str) -> None:
    assert split_sentences(text) == [text]


def test_lowercase_continuation_is_not_a_boundary() -> None:
    assert split_sentences("It costs approx. ten dollars.") == ["It costs approx. ten dollars."]


def test_bullets_become_separate_points() -> None:
    text = "- First bullet\n- Second bullet\n• Third one\n1. Numbered item"
    assert split_sentences(text) == ["First bullet", "Second bullet", "Third one", "Numbered item"]


def test_soft_wrapped_lines_are_joined() -> None:
    text = "This sentence was wrapped\nacross two lines. And this is next."
    assert split_sentences(text) == [
        "This sentence was wrapped across two lines.",
        "And this is next.",
    ]


def test_heading_line_without_punctuation_stands_alone() -> None:
    assert split_sentences("Why it matters\nHeat kills more people than floods.") == [
        "Why it matters",
        "Heat kills more people than floods.",
    ]


def test_regression_legacy_split_on_every_period() -> None:
    # The prototype split on every "." which broke numbers and initials.
    assert split_sentences("Growth was 2.5x in Q3.") == ["Growth was 2.5x in Q3."]


def test_empty_and_whitespace_input() -> None:
    assert split_sentences("") == []
    assert split_sentences("   \n\n  ") == []


def test_split_blocks_handles_crlf_and_extra_blank_lines() -> None:
    assert split_blocks("A one.\r\n\r\n\r\nB two.\n \nC three.") == ["A one.", "B two.", "C three."]


def test_strip_bullet_and_normalize() -> None:
    assert strip_bullet("  • point") == "point"
    # Wingdings-style arrows and checks that PDF exports keep as text.
    for mark in "➢➤►▸→✓❖■":
        assert strip_bullet(f"{mark} Integration") == "Integration"
    assert strip_bullet("→") == "→"  # a lone mark is content, not a bullet
    assert strip_bullet("a) point") == "point"
    assert normalize_whitespace(" a \t b\n c ") == "a b c"
