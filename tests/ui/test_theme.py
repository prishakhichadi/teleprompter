import pytest

from throughline.ui.theme import DARK, LIGHT, ThemeMode, contrast_ratio, stylesheet

AA_TEXT = 4.5


@pytest.mark.parametrize("palette", [LIGHT, DARK], ids=["light", "dark"])
def test_text_meets_wcag_aa(palette) -> None:
    for surface in (palette.background, palette.surface):
        assert contrast_ratio(palette.text, surface) >= AA_TEXT
        assert contrast_ratio(palette.text_muted, surface) >= AA_TEXT
    assert contrast_ratio(palette.accent_text, palette.accent) >= AA_TEXT


@pytest.mark.parametrize("palette", [LIGHT, DARK], ids=["light", "dark"])
def test_overlay_text_readable(palette) -> None:
    assert contrast_ratio(palette.overlay_text, palette.overlay_background) >= 7
    assert contrast_ratio(palette.overlay_muted, palette.overlay_background) >= AA_TEXT
    assert contrast_ratio(palette.attention, palette.overlay_background) >= 3


def test_no_red_in_palettes() -> None:
    for palette in (LIGHT, DARK):
        for value in (palette.attention, palette.accent):
            r, g = int(value[1:3], 16), int(value[3:5], 16)
            assert not (r > 180 and g < 80), value


def test_stylesheet_scales_and_switches_mode() -> None:
    light, dark = stylesheet(ThemeMode.LIGHT), stylesheet(ThemeMode.DARK, scale=1.5)
    assert LIGHT.background in light
    assert DARK.background in dark
    assert light != dark


def test_contrast_ratio_extremes() -> None:
    assert contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21, abs=0.01)
    assert contrast_ratio("#777777", "#777777") == pytest.approx(1)
