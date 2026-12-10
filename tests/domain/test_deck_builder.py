import pytest

from throughline.domain.deck_builder import assign_script_to_slides, build_deck
from throughline.domain.model import Deck, Importance, Point, PointSource, Slide


def _slides() -> list[Slide]:
    return [
        Slide(0, "Intro", ("Why trees matter",), "Good morning. Trees cool our cities."),
        Slide(
            1,
            "Costs",
            ("A tree costs $300", "Volunteers water them"),
            "Planting a tree costs about 300 dollars. It pays back twice.",
        ),
        Slide(2, "Questions"),
    ]


def test_notes_become_points_with_bullets_as_aliases() -> None:
    deck = build_deck(_slides())
    cost = deck.point("s1.n0")
    assert cost.source is PointSource.NOTES
    assert cost.aliases == ("A tree costs $300",)
    assert cost.tier is Importance.KEY


def test_unmatched_bullets_are_low_importance_points() -> None:
    deck = build_deck(_slides())
    orphan = deck.point("s1.b0")
    assert orphan.text == "Volunteers water them"
    assert orphan.tier is Importance.LOW


def test_title_only_slide_contributes_title_point() -> None:
    deck = build_deck(_slides())
    assert deck.points_on(2)[0].id == "s2.t"


def test_bullets_only_slide_uses_bullets_as_points() -> None:
    deck = build_deck([Slide(0, "Inputs", ("Water from roots", "Light from the sun"))])
    assert [p.id for p in deck] == ["s0.t", "s0.b0", "s0.b1"]
    assert all(p.tier is not Importance.LOW for p in deck if p.id != "s0.t")


def test_a_marked_line_heading_unmarked_lines_is_a_heading() -> None:
    """A lecture deck's outline: marked headings, unmarked lines nested under them."""
    bullets = (
        "➢ Images of the brain",
        "Scans, sketches and models of the cortex",
        "➢ Memory and sleep",
        "Sleep moves the day into long-term storage",
        "➢ Sleep protects memory",
        "➢ Rest beats cramming",
    )
    deck = build_deck([Slide(0, "Sleep", bullets)])
    tiers = {p.text: p.tier for p in deck}
    assert tiers["Images of the brain"] is Importance.LOW
    assert tiers["Memory and sleep"] is Importance.LOW
    # Marked lines with marked siblings are statements, short or not.
    assert tiers["Sleep protects memory"] is not Importance.LOW
    assert tiers["Rest beats cramming"] is not Importance.LOW
    assert tiers["Scans, sketches and models of the cortex"] is not Importance.LOW


def test_title_anchors_the_start_of_its_slide() -> None:
    """Reading a slide's title used to match a line elsewhere, often far down."""
    deck = build_deck(
        [
            Slide(0, "➢ The shadow is not seen directly", ("We see it in other people.",)),
            Slide(1, "Calvin cycle", ("The Calvin cycle fixes carbon",)),
            Slide(2, "Forgetting is useful", ("We forget fast", "Why forgetting is useful")),
        ]
    )
    title = deck.points[0]
    assert (title.id, title.text, title.order) == ("s0.t", "The shadow is not seen directly", 0)
    assert title.tier is Importance.LOW  # never reported missed, not in coverage
    assert deck.point("s0.b0").order == 1
    # A title the slide opens with is tracked through that first line instead...
    assert [p.id for p in deck.points_on(1)] == ["s1.b0"]
    # ...but one echoed at the bottom still anchors the top, or reading it jumps there.
    assert deck.points_on(2)[0].id == "s2.t"
    # The script view lists a slide's lines, not its title anchor.
    assert [p.id for p in deck.script_points_on(0)] == ["s0.b0"]
    assert len(deck.script_points) == 4


def test_a_title_only_slide_still_shows_its_title() -> None:
    deck = build_deck([Slide(0, "Questions?", ())])
    assert [p.id for p in deck.script_points_on(0)] == ["s0.t"]


def test_pasted_script_overrides_notes_in_order() -> None:
    deck = build_deck(_slides(), script="Hello there friends.\n\nMoney talk here.")
    assert deck.point("s0.n0").text == "Hello there friends."
    assert deck.point("s0.n0").source is PointSource.SCRIPT
    assert deck.point("s1.n0").text == "Money talk here."


def test_script_markers_assign_blocks_to_slides() -> None:
    assignment = assign_script_to_slides("Slide 2: second.\n\n[1] first.\n\nmore first.", 3)
    assert assignment.explicit_markers
    assert assignment.blocks == {1: "second.", 0: "first.\n\nmore first."}


def test_extra_script_blocks_append_to_last_slide() -> None:
    assignment = assign_script_to_slides("a.\n\nb.\n\nc.", 2)
    assert assignment.blocks == {0: "a.", 1: "b.\n\nc."}


def test_empty_inputs() -> None:
    assert assign_script_to_slides("", 3).blocks == {}
    assert assign_script_to_slides("text", 0).blocks == {}
    deck = build_deck([])
    assert deck.is_empty
    assert deck.title == "Untitled presentation"


def test_deck_lookup_and_must_say() -> None:
    deck = build_deck(_slides())
    marked = deck.with_must_say(["s1.b0"])
    assert marked.point("s1.b0").must_say
    assert marked.point("s1.b0").tier is Importance.KEY
    assert not deck.point("s1.b0").must_say
    with pytest.raises(KeyError):
        deck.with_must_say(["nope"])
    assert len(deck) == len(list(deck))


def test_duplicate_point_ids_rejected() -> None:
    point = Point("x", 0, 0, "t", PointSource.NOTES, 0.5)
    with pytest.raises(ValueError, match="unique"):
        Deck("d", (), (point, point))


def test_slide_number_is_one_based() -> None:
    assert Slide(0).number == 1
