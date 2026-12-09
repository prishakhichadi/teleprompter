import json
from pathlib import Path

import pytest

from throughline.domain.analytics import SessionLog, build_report
from throughline.domain.deck_builder import build_deck
from throughline.domain.model import Slide
from throughline.report.render import clock, to_html, to_markdown
from throughline.services.history import SessionHistory


@pytest.fixture
def report():
    deck = build_deck(
        [Slide(0, "Intro", (), "Trees cool cities. Shade matters <a lot>.")], title="T&T"
    )
    log = SessionLog(started_at=0.0, ended_at=125.0)
    log.missed[deck.points[0].id] = 10.0
    return build_report(deck, log)


def test_clock_formats_minutes_and_seconds() -> None:
    assert clock(0) == "0:00"
    assert clock(125.4) == "2:05"


def test_markdown_and_html_reports(report) -> None:
    markdown = to_markdown(report)
    assert markdown.startswith("# T&T")
    assert "| 1. Intro |" in markdown
    assert "Nothing left your device" in markdown
    html = to_html(report)
    assert "T&amp;T" in html
    assert "&lt;a lot&gt;" in html or "<a lot>" not in html


def test_history_round_trip_and_progress_table(tmp_path: Path, report) -> None:
    history = SessionHistory(tmp_path)
    history.save("a", "2026-12-01 10:00", "rehearsal", report)
    history.save("b", "2026-12-02 10:00", "rehearsal", report)
    (tmp_path / "broken.json").write_text("{", encoding="utf-8")
    entries = history.entries("T&T")
    assert [e.session_id for e in entries] == ["a", "b"]
    assert history.entries("other") == []
    assert "Your progress on this deck" in to_markdown(report, entries)
    saved = json.loads((tmp_path / "a.json").read_text(encoding="utf-8"))
    assert saved["report"]["deck_title"] == "T&T"
    assert history.clear() == 3
