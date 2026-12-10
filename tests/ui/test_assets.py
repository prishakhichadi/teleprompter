import pytest
from PySide6.QtGui import QFontDatabase

from throughline.ui.assets import (
    DISPLAY_FAMILY,
    UI_FAMILY,
    icon,
    icon_names,
    icon_pixmap,
    load_fonts,
    ui_font,
)

pytestmark = pytest.mark.gui


def test_bundled_fonts_register(qapp) -> None:
    assert load_fonts()
    families = QFontDatabase.families()
    assert UI_FAMILY in families
    assert DISPLAY_FAMILY in families


def test_tabular_figures_feature(qapp) -> None:
    font = ui_font(14, tabular=True)
    assert font.pixelSize() == 14
    assert font.featureValue(font.Tag("tnum")) == 1


def test_every_icon_renders_tinted(qapp) -> None:
    names = icon_names()
    assert len(names) > 40
    for name in names:
        image = icon_pixmap(name, "#FF0000", 16).toImage()
        painted = [
            image.pixelColor(x, y)
            for x in range(image.width())
            for y in range(image.height())
            if image.pixelColor(x, y).alpha() > 200
        ]
        assert painted, name
        assert all(c.red() > 200 and c.green() < 60 for c in painted), name


def test_icon_has_disabled_variant(qapp) -> None:
    result = icon("mic", "#000000", disabled="#888888")
    assert not result.isNull()
