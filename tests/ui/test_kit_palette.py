import pytest
from PySide6.QtCore import Qt

from throughline.ui.kit.palette import Command, CommandPalette, match_score, rank

pytestmark = pytest.mark.gui


def _commands(log: list[str]) -> list[Command]:
    return [
        Command("New presentation", lambda: log.append("new"), keywords=("open", "file")),
        Command("Settings", lambda: log.append("settings"), keywords=("preferences",)),
        Command("Export report as PDF…", lambda: log.append("pdf")),
    ]


def test_matching_prefers_prefixes_then_word_starts_then_subsequences() -> None:
    new, settings, pdf = _commands([])
    assert match_score("", new) == 0.0
    assert match_score("new", new) > match_score("pres", new) > match_score("nwp", new)
    assert match_score("xyz", new) is None
    assert match_score("prefer", settings) is not None  # keywords count too
    assert [c.title for c in rank("pdf", [new, settings, pdf])] == ["Export report as PDF…"]


def test_palette_filters_moves_and_runs(qtbot) -> None:
    log: list[str] = []
    palette = CommandPalette(None, _commands(log))
    qtbot.addWidget(palette)
    assert len(palette.results()) == 3
    qtbot.keyClicks(palette.search, "sett")
    assert [c.title for c in palette.results()] == ["Settings"]
    palette.search.clear()
    qtbot.keyClick(palette.search, Qt.Key.Key_Down)
    assert palette.selected().title == "Settings"
    qtbot.keyClick(palette.search, Qt.Key.Key_Return)
    assert palette.chosen is not None
    palette.chosen.action()
    assert log == ["settings"]


def test_palette_shows_an_empty_state(qtbot) -> None:
    palette = CommandPalette(None, _commands([]))
    qtbot.addWidget(palette)
    palette.search.setText("qqqq")
    assert palette.results() == []
    assert palette.empty.isVisibleTo(palette)
