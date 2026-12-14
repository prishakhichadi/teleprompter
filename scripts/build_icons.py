"""Render the app icon and logo from the brand mark.

Writes packaging/icons/Throughline.{icns,ico,png} and the logo as SVG for the
README (docs/images/mark.svg) and the website (site/images/mark.svg, also its
favicon).

    QT_QPA_PLATFORM=offscreen uv run python scripts/build_icons.py

The mark is drawn by ``throughline.ui.shell.paint_mark``, so the icon and the
sidebar always match. The macOS icon follows Apple's app-icon grid: an 824 px
tile centred on a 1024 px canvas with a soft shadow beneath. ``iconutil`` (macOS
only) builds the .icns; the .ico and .png are written everywhere.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from throughline.ui.shell import paint_mark  # noqa: E402

OUT = ROOT / "packaging" / "icons"
CANVAS = 1024
TILE = 824
"""Apple's grid: the body of a macOS app icon is 824 of 1024 px."""
SHADOW_PX = 28
ICONSET = (16, 32, 64, 128, 256, 512, 1024)
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def render(size: int, *, shadow: bool) -> QImage:
    """The icon at ``size`` px square, on a transparent background."""
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    scale = size / CANVAS
    tile = TILE * scale
    left = (size - tile) / 2
    top = left - (SHADOW_PX * scale if shadow else 0) / 2
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    if shadow:
        # Layered, offset downwards, fading out: the soft shadow macOS icons carry.
        painter.setPen(Qt.PenStyle.NoPen)
        for i in range(12, 0, -1):
            spread = i * SHADOW_PX * scale / 12
            alpha = 0.011 * (13 - i)
            painter.setBrush(QColor(10, 11, 16, round(255 * alpha)))
            radius = tile * 6 / 22 + spread
            painter.drawRoundedRect(
                QRectF(
                    left - spread,
                    top - spread + SHADOW_PX * scale * 0.6,
                    tile + 2 * spread,
                    tile + 2 * spread,
                ),
                radius,
                radius,
            )
    paint_mark(painter, QRectF(left, top, tile, tile))
    painter.end()
    return image


def build_icns(out: Path) -> bool:
    if shutil.which("iconutil") is None:
        print("iconutil not found (macOS only): skipped the .icns")
        return False
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "Throughline.iconset"
        iconset.mkdir()
        for size in ICONSET[:-1]:
            render(size, shadow=True).save(str(iconset / f"icon_{size}x{size}.png"))
            render(size * 2, shadow=True).save(str(iconset / f"icon_{size}x{size}@2x.png"))
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(out)], check=True)
    return True


def build_ico(out: Path) -> None:
    from PIL import Image

    big = Path(tempfile.mkstemp(suffix=".png")[1])
    try:
        # Windows draws no tile shadow of its own, but a flush tile looks cramped
        # in Explorer: keep the grid's margin, drop the shadow.
        render(256, shadow=False).save(str(big))
        Image.open(big).save(out, sizes=[(s, s) for s in ICO_SIZES])
    finally:
        big.unlink(missing_ok=True)


LOGO_TARGETS = (ROOT / "docs" / "images" / "mark.svg", ROOT / "site" / "images" / "mark.svg")
LOGO_PX = 220


def build_logo(out: Path) -> None:
    """The mark as an SVG, the tile filling the canvas (no icon grid margin)."""
    from PySide6.QtSvg import QSvgGenerator

    generator = QSvgGenerator()
    generator.setFileName(str(out))
    generator.setSize(QSize(LOGO_PX, LOGO_PX))
    generator.setViewBox(QRect(0, 0, LOGO_PX, LOGO_PX))
    generator.setTitle("Throughline")
    painter = QPainter(generator)
    paint_mark(painter, QRectF(0, 0, LOGO_PX, LOGO_PX))
    painter.end()
    # Qt sizes the file in millimetres; plain pixels scale as an <img> expects.
    text = out.read_text(encoding="utf-8")
    text = re.sub(
        r'width="[0-9.]+mm" height="[0-9.]+mm"', f'width="{LOGO_PX}" height="{LOGO_PX}"', text
    )
    out.write_text(text.replace("<desc>Generated with Qt</desc>\n", ""), encoding="utf-8")


def main() -> int:
    _app = QGuiApplication(sys.argv[:1])
    OUT.mkdir(parents=True, exist_ok=True)
    render(CANVAS, shadow=True).save(str(OUT / "Throughline.png"))
    build_icns(OUT / "Throughline.icns")
    build_ico(OUT / "Throughline.ico")
    for target in LOGO_TARGETS:
        build_logo(target)
        print(f"{target.relative_to(ROOT)}  {target.stat().st_size // 1024} KB")
    for path in sorted(OUT.iterdir()):
        print(f"{path.relative_to(ROOT)}  {path.stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
