"""Read slide text and speaker notes from PowerPoint (.pptx) files."""

from __future__ import annotations

import logging
import zipfile
from typing import TYPE_CHECKING, Any

from throughline.domain.model import Slide
from throughline.errors import DeckImportError

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

logger = logging.getLogger(__name__)


def load_pptx_slides(path: Path) -> list[Slide]:
    """Extract title, bullet lines and speaker notes from every slide.

    Text is gathered from text frames, tables and grouped shapes, in reading
    order. Hidden slides are skipped because they are not presented.
    """
    from pptx import Presentation
    from pptx.exc import PackageNotFoundError

    try:
        presentation = Presentation(str(path))
    except (PackageNotFoundError, zipfile.BadZipFile, KeyError) as exc:
        raise DeckImportError(
            f"{path.name} is not a readable PowerPoint file.",
            fix="Re-save it from PowerPoint or Keynote as .pptx and try again.",
        ) from exc

    slides: list[Slide] = []
    for slide in presentation.slides:
        if slide._element.get("show") == "0":
            logger.debug("Skipping hidden slide")
            continue
        title_shape = slide.shapes.title
        title = _clean(title_shape.text_frame.text) if title_shape is not None else ""
        lines: list[str] = []
        for shape in _iter_shapes(slide.shapes):
            if title_shape is not None and shape.shape_id == title_shape.shape_id:
                continue
            lines.extend(_shape_lines(shape))
        notes = ""
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
        slides.append(Slide(len(slides), title, tuple(lines), notes))
    logger.info("Loaded %d slides from %s", len(slides), path.name)
    return slides


def _iter_shapes(shapes: Any) -> Iterator[Any]:
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from _iter_shapes(shape.shapes)
        else:
            yield shape


def _shape_lines(shape: Any) -> list[str]:
    lines: list[str] = []
    if getattr(shape, "has_text_frame", False):
        for paragraph in shape.text_frame.paragraphs:
            text = _clean("".join(run.text for run in paragraph.runs) or paragraph.text)
            if text:
                lines.append(text)
    if getattr(shape, "has_table", False):
        for row in shape.table.rows:
            cells = [_clean(cell.text) for cell in row.cells]
            row_text = " · ".join(cell for cell in cells if cell)
            if row_text:
                lines.append(row_text)
    return lines


def _clean(text: str) -> str:
    return " ".join(text.replace("\x0b", " ").split())
