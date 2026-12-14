import pytest

from throughline.domain.importance import score_importance
from throughline.domain.model import NORMAL_IMPORTANCE
from throughline.domain.text import content_words, lexical_overlap, stem, tokenize


def test_tokenize_keeps_contractions() -> None:
    assert tokenize("We’re ready, aren't we?") == ["we're", "ready", "aren't", "we"]


@pytest.mark.parametrize(
    ("a", "b"),
    [("shaded", "shade"), ("trees", "tree"), ("cities", "city"), ("cooling", "cools")],
)
def test_stem_conflates_simple_inflections(a: str, b: str) -> None:
    assert stem(a) == stem(b)


def test_stem_keeps_double_s_words() -> None:
    assert stem("process") == "process"


def test_content_words_drop_stopwords() -> None:
    assert content_words("This is the key idea") == {"key", "idea"}


def test_lexical_overlap() -> None:
    assert lexical_overlap("street trees cool cities", "Trees cool the city streets") == 1.0
    assert lexical_overlap("apples", "oranges") == 0.0
    assert lexical_overlap("", "anything") == 0.0


def test_regression_is_substring_does_not_mark_everything_important() -> None:
    # The prototype gave weight 1.0 to any sentence containing "is" (e.g. "this").
    plain = score_importance("This list shows his schedule", echoed_on_slide=False)
    emphasized = score_importance("The key point is cost", echoed_on_slide=False)
    assert plain < emphasized


def test_phatic_phrases_are_low() -> None:
    assert score_importance("Good morning everyone.", echoed_on_slide=True) < 0.35
    assert score_importance("Thank you.", echoed_on_slide=False) < 0.35


def test_slide_echo_and_facts_raise_importance() -> None:
    base = score_importance("Trees help cities in many ways", echoed_on_slide=False)
    echoed = score_importance("Trees help cities in many ways", echoed_on_slide=True)
    fact = score_importance("Trees cut cooling costs by 30 percent", echoed_on_slide=False)
    assert echoed > base
    assert fact > base


def test_score_is_clamped() -> None:
    text = "The key point: we must remember 90% cost cuts, I am asking for it"
    assert score_importance(text, echoed_on_slide=True, title="cost cuts") <= 1.0


@pytest.mark.parametrize(
    "label",
    ["Integration", "Collective projection", "Shadow becomes known through", "Causes include:"],
)
def test_section_labels_and_lead_ins_are_low_importance(label: str) -> None:
    score = score_importance(label, echoed_on_slide=True, title="The shadow and integration")
    assert score < NORMAL_IMPORTANCE


@pytest.mark.parametrize(
    "point", ["Water from roots", "Revenue up 40%", "Remember this", "Projection."]
)
def test_terse_statements_are_not_labels(point: str) -> None:
    assert score_importance(point, echoed_on_slide=True) >= NORMAL_IMPORTANCE
