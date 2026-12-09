from __future__ import annotations

from pathlib import Path

import pytest

from throughline.errors import DeckImportError
from throughline.slides.importers import load_slides, slides_from_script_text

SAMPLE = Path(__file__).resolve().parents[2] / "src/throughline/resources/sample_deck.pptx"


def test_markdown_headings_become_sections(tmp_path: Path) -> None:
    path = tmp_path / "talk.md"
    path.write_text("# Intro\nHello there.\n\n## Costs\nTrees cost money.\nThey pay back.")
    slides = load_slides(path)
    assert [s.title for s in slides] == ["Intro", "Costs"]
    assert "pay back" in slides[1].notes


def test_plain_text_blocks_become_sections(tmp_path: Path) -> None:
    path = tmp_path / "talk.txt"
    path.write_text("First part.\n\nSecond part.", encoding="utf-16")
    assert [s.notes for s in load_slides(path)] == ["First part.", "Second part."]


def test_docx_headings(tmp_path: Path) -> None:
    from docx import Document

    document = Document()
    document.add_heading("Problem", level=1)
    document.add_paragraph("Cities are hot.")
    document.add_heading("Fix", level=1)
    document.add_paragraph("Plant trees.")
    path = tmp_path / "script.docx"
    document.save(str(path))
    slides = load_slides(path)
    assert [(s.title, s.notes) for s in slides] == [
        ("Problem", "Cities are hot."),
        ("Fix", "Plant trees."),
    ]


def test_pdf_pages_become_slides(tmp_path: Path) -> None:
    from pypdf import PdfWriter

    path = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with path.open("wb") as handle:
        writer.write(handle)
    with pytest.raises(DeckImportError, match="no selectable text"):
        load_slides(path)


def test_pptx_dispatch() -> None:
    assert len(load_slides(SAMPLE)) == 5


@pytest.mark.parametrize(
    ("name", "message"),
    [("deck.key", "can't be read directly"), ("deck.xyz", "isn't a supported file")],
)
def test_unsupported_formats(tmp_path: Path, name: str, message: str) -> None:
    path = tmp_path / name
    path.write_text("x")
    with pytest.raises(DeckImportError, match=message):
        load_slides(path)


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(DeckImportError, match="Couldn't find"):
        load_slides(tmp_path / "gone.pptx")


def test_broken_docx_and_pdf(tmp_path: Path) -> None:
    for name in ("bad.docx", "bad.pdf"):
        path = tmp_path / name
        path.write_bytes(b"garbage")
        with pytest.raises(DeckImportError):
            load_slides(path)


def test_empty_script_text() -> None:
    assert slides_from_script_text("") == []
