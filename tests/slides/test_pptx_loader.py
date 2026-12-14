from __future__ import annotations

from pathlib import Path

import pytest

from throughline.errors import DeckImportError
from throughline.slides.pptx_loader import load_pptx_slides

SAMPLE = Path(__file__).resolve().parents[2] / "src/throughline/resources/sample_deck.pptx"


def test_reads_titles_bullets_and_notes() -> None:
    slides = load_pptx_slides(SAMPLE)
    assert len(slides) == 5
    assert slides[1].title == "The urban heat island"
    assert slides[1].bullets[0].startswith("Cities run up to 7°C")
    assert slides[1].notes.startswith("Cities are measurably hotter")


def test_regression_bullets_are_separate_lines() -> None:
    # The prototype joined all slide text into one "sentence".
    slides = load_pptx_slides(SAMPLE)
    assert len(slides[2].bullets) == 3


def test_reads_tables_and_groups_and_skips_hidden(tmp_path: Path) -> None:
    from pptx import Presentation
    from pptx.util import Inches

    prs = Presentation()
    blank = prs.slide_layouts[6]
    slide = prs.slides.add_slide(blank)
    table = slide.shapes.add_table(2, 2, Inches(1), Inches(1), Inches(4), Inches(2)).table
    table.cell(0, 0).text = "Metric"
    table.cell(0, 1).text = "Value"
    group = slide.shapes.add_group_shape()
    box = group.shapes.add_textbox(Inches(1), Inches(4), Inches(3), Inches(1))
    box.text_frame.text = "Grouped text"
    hidden = prs.slides.add_slide(blank)
    hidden._element.set("show", "0")
    path = tmp_path / "deck.pptx"
    prs.save(str(path))

    slides = load_pptx_slides(path)
    assert len(slides) == 1
    assert "Metric · Value" in slides[0].bullets
    assert "Grouped text" in slides[0].bullets


def test_unreadable_file_raises_friendly_error(tmp_path: Path) -> None:
    bogus = tmp_path / "broken.pptx"
    bogus.write_text("not a zip")
    with pytest.raises(DeckImportError) as info:
        load_pptx_slides(bogus)
    assert "PowerPoint" in info.value.user_text()
