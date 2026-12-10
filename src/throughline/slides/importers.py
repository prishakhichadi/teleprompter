"""Import decks and scripts from .pptx, .pdf, .docx, .txt and .md files.

Every importer returns ``Slide`` objects so the rest of the app does not care
where the content came from. Scripts without slides become one "slide" per
section (a Markdown/Word heading or a blank-line-separated block).
"""

from __future__ import annotations

import logging
import math
import re
from typing import TYPE_CHECKING, Any, Final

from throughline.domain.model import Slide
from throughline.domain.segmentation import split_blocks, strip_bullet
from throughline.errors import DeckImportError

if TYPE_CHECKING:
    from pathlib import Path

logger = logging.getLogger(__name__)

SUPPORTED_SUFFIXES: Final = (".pptx", ".pdf", ".docx", ".txt", ".md")
_MARKDOWN_HEADING: Final = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
_MAX_FILE_BYTES: Final = 200 * 1024 * 1024


def load_slides(path: Path) -> list[Slide]:
    """Dispatch on file extension; raises ``DeckImportError`` with a fix."""
    suffix = path.suffix.lower()
    if not path.is_file():
        raise DeckImportError(f"Couldn't find {path.name}.", fix="Choose the file again.")
    if path.stat().st_size > _MAX_FILE_BYTES:
        raise DeckImportError(
            f"{path.name} is larger than 200 MB.",
            fix="Export a copy without embedded videos and try again.",
        )
    if suffix == ".pptx":
        from throughline.slides.pptx_loader import load_pptx_slides

        return load_pptx_slides(path)
    if suffix == ".pdf":
        return load_pdf_slides(path)
    if suffix == ".docx":
        return load_docx_script(path)
    if suffix in {".txt", ".md"}:
        return slides_from_script_text(_read_text(path))
    if suffix in {".ppt", ".key"}:
        raise DeckImportError(
            f"{path.suffix} files can't be read directly.",
            fix="Use File → Export (Keynote) or Save As (PowerPoint) to make a .pptx copy.",
        )
    raise DeckImportError(
        f"{path.name} isn't a supported file.",
        fix="Use a PowerPoint (.pptx), PDF, Word (.docx), or text (.txt/.md) file.",
    )


def _read_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise DeckImportError(
        f"Couldn't read the text in {path.name}.", fix="Save it as UTF-8 text and try again."
    )


def slides_from_script_text(text: str) -> list[Slide]:
    """Markdown headings start sections; otherwise each block is a section."""
    lines = text.replace("\r\n", "\n").split("\n")
    if any(_MARKDOWN_HEADING.match(line) for line in lines):
        return _sections_from_headings(lines)
    return [Slide(i, "", (), block) for i, block in enumerate(split_blocks(text))]


def _sections_from_headings(lines: list[str]) -> list[Slide]:
    slides: list[Slide] = []
    title = ""
    body: list[str] = []

    def flush() -> None:
        notes = "\n".join(body).strip()
        if title or notes:
            slides.append(Slide(len(slides), title, (), notes))

    for line in lines:
        heading = _MARKDOWN_HEADING.match(line)
        if heading:
            flush()
            title, body = heading.group(1).strip(), []
        else:
            body.append(line)
    flush()
    return slides


def load_docx_script(path: Path) -> list[Slide]:
    import zipfile

    from docx import Document
    from docx.opc.exceptions import PackageNotFoundError

    try:
        document = Document(str(path))
    except (PackageNotFoundError, zipfile.BadZipFile, KeyError) as exc:
        raise DeckImportError(
            f"{path.name} is not a readable Word file.", fix="Re-save it as .docx and try again."
        ) from exc
    lines: list[str] = []
    for paragraph in document.paragraphs:
        style = (paragraph.style.name if paragraph.style is not None else "") or ""
        text = paragraph.text.strip()
        if style.lower().startswith(("heading", "title")) and text:
            lines.append(f"# {text}")
        else:
            lines.append(text)
    return slides_from_script_text("\n".join(lines))


def load_pdf_slides(path: Path) -> list[Slide]:
    """Each page becomes a slide. The title is the text set clearly larger than the
    rest; a page in one size takes its first line. Everything else is bullets."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(str(path))
        pages = [_pdf_page_lines(page) for page in reader.pages]
    except (PdfReadError, OSError, ValueError) as exc:
        raise DeckImportError(
            f"{path.name} is not a readable PDF.", fix="Export the slides to PDF again."
        ) from exc
    slides: list[Slide] = []
    for lines, heading in pages:
        if heading:
            title = strip_bullet(" ".join(heading))
            bullets = tuple(line for line in lines if line not in heading)
        elif lines:
            title, bullets = strip_bullet(lines[0]), tuple(lines[1:])
        else:
            title, bullets = "", ()
        slides.append(Slide(len(slides), title, bullets, ""))
    if not any(s.title or s.bullets for s in slides):
        raise DeckImportError(
            f"{path.name} has no selectable text (it may be images only).",
            fix="Export from your slide app with text, or use the .pptx instead.",
        )
    return slides


TITLE_SIZE_RATIO: Final = 1.2
"""Text this much larger than the page's usual size is its title."""


def _pdf_page_lines(page: Any) -> tuple[list[str], list[str]]:
    """The page's text lines in extraction order, and the lines that form its title.

    Slide apps often store the title placeholder after the body, so extraction
    order alone puts it last. Type size is a steadier signal.
    """
    runs: list[tuple[float, str]] = []

    def visit(text: str, cm: Any, tm: Any, _font: Any, size: float) -> None:
        clean = " ".join(text.split())
        if clean:
            scale = math.hypot(tm[0], tm[1]) * math.hypot(cm[0], cm[1])
            runs.append((float(size) * (scale or 1.0), clean))

    text = page.extract_text(visitor_text=visit) or ""
    lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    if not runs:
        return lines, []
    sizes = sorted(size for size, _ in runs)
    usual, largest = sizes[len(sizes) // 2], sizes[-1]
    if largest < usual * TITLE_SIZE_RATIO:
        return lines, []
    big = {clean for size, clean in runs if size >= largest / TITLE_SIZE_RATIO}
    heading = [line for line in lines if line in big or strip_bullet(line) in big]
    return lines, heading
