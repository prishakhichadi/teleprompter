import pytest

from throughline.ui.theme import manager, stylesheet, text_contrast_ok
from throughline.ui.tokens import (
    DARK,
    LIGHT,
    OVERLAY,
    ThemeMode,
    contrast_ratio,
    mix,
    palette,
    rgba,
)

AA_TEXT = 4.5


@pytest.mark.parametrize("p", [LIGHT, DARK], ids=["light", "dark"])
def test_every_text_role_meets_wcag_aa(p) -> None:
    assert text_contrast_ok(p)
    assert contrast_ratio(p.on_accent, p.accent) >= AA_TEXT
    assert contrast_ratio(p.on_danger, p.danger) >= AA_TEXT


def test_overlay_text_readable_from_a_distance() -> None:
    assert contrast_ratio(OVERLAY.text, OVERLAY.card) >= 12
    assert contrast_ratio(OVERLAY.text_secondary, OVERLAY.card) >= AA_TEXT
    assert contrast_ratio(OVERLAY.text_muted, OVERLAY.card) >= 5
    assert contrast_ratio(OVERLAY.attention, OVERLAY.card) >= AA_TEXT
    assert contrast_ratio(OVERLAY.accent, OVERLAY.card) >= AA_TEXT


def test_no_red_in_signal_colours() -> None:
    for value in (LIGHT.attention, DARK.attention, LIGHT.accent, DARK.accent, OVERLAY.attention):
        r, g = int(value[1:3], 16), int(value[3:5], 16)
        assert not (r > 180 and g < 80), value


def test_stylesheet_switches_mode_and_never_sets_fonts() -> None:
    light, dark = stylesheet(ThemeMode.LIGHT), stylesheet(ThemeMode.DARK)
    assert LIGHT.canvas in light
    assert DARK.canvas in dark
    for sheet in (light, dark):
        assert "font-size" not in sheet
        assert "font-family" not in sheet


def test_helpers() -> None:
    assert rgba("#FF8000", 0.5) == "rgba(255, 128, 0, 128)"
    assert mix("#FFFFFF", "#000000", 0.5) == "#808080"
    assert palette(ThemeMode.DARK) is DARK
    assert contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21, abs=0.01)
    assert contrast_ratio("#777777", "#777777") == pytest.approx(1)


@pytest.mark.gui
def test_manager_applies_and_notifies(qapp) -> None:
    seen = []
    manager().changed.connect(seen.append)
    manager().apply(qapp, ThemeMode.DARK)
    assert manager().palette is DARK
    assert seen[-1] is DARK
    manager().apply(qapp, ThemeMode.LIGHT)
