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


def _write_pdf(path: Path, pages: list[list[tuple[float, float, str]]]) -> None:
    """A minimal PDF whose pages draw (size, y, text) runs in Helvetica, in the given order."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b""]
    font_id = 3
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    kids = []
    for runs in pages:
        stream = "".join(
            f"BT /F1 {size} Tf 50 {y} Td ({text}) Tj ET\n" for size, y, text in runs
        ).encode()
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
        content_id = len(objects)
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 960 540] "
            b"/Resources << /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>" % (font_id, content_id)
        )
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    path.write_bytes(bytes(out))


def test_pdf_title_is_the_largest_text_even_when_stored_last(tmp_path: Path) -> None:
    # Slide apps often write the title placeholder after the body, so the first
    # extracted line is a bullet. The title is the line set in the largest type.
    path = tmp_path / "deck.pdf"
    _write_pdf(
        path,
        [
            [
                (20, 400, "Cities run hotter than the countryside"),
                (20, 370, "Asphalt holds heat"),
                (32, 460, "The urban heat island"),
            ],
            [
                (20, 400, "Trees shade streets"),
                (32, 460, "What trees do"),
                (20, 370, "They cool the air"),
            ],
        ],
    )
    slides = load_slides(path)
    assert [s.title for s in slides] == ["The urban heat island", "What trees do"]
    assert slides[0].bullets == ("Cities run hotter than the countryside", "Asphalt holds heat")
    assert slides[1].bullets == ("Trees shade streets", "They cool the air")


def test_pdf_with_one_text_size_takes_its_first_line_as_title(tmp_path: Path) -> None:
    path = tmp_path / "plain.pdf"
    _write_pdf(path, [[(20, 460, "Agenda"), (20, 400, "Where we are"), (20, 370, "What is next")]])
    (slide,) = load_slides(path)
    assert (slide.title, slide.bullets) == ("Agenda", ("Where we are", "What is next"))
