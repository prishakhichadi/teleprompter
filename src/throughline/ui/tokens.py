"""Design tokens for the "Stage light" direction (see docs/design/DIRECTION.md).

Everything visual comes from here: colour roles for light and dark, the overlay's own
always-dark palette, a type scale in logical pixels (the same physical size on every
OS), a 4/8 px spacing scale, radii, elevation and motion. Widgets never hard-code a
colour or a size; ``tests/ui/test_theme.py`` checks text contrast against WCAG AA.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Final


class ThemeMode(Enum):
    LIGHT = "light"
    DARK = "dark"


@dataclass(frozen=True, slots=True)
class Palette:
    """Semantic colour roles. Every value is ``#RRGGBB``; alphas are applied in code."""

    canvas: str
    """The window background."""
    sidebar: str
    surface: str
    """Cards and panels."""
    elevated: str
    """Popovers, menus, dialogs, hovered cards."""
    sunken: str
    """Inputs and wells."""
    border: str
    border_strong: str
    text: str
    text_secondary: str
    text_muted: str
    """Captions, placeholders and hints. Still AA on every surface."""
    accent: str
    accent_hover: str
    accent_pressed: str
    on_accent: str
    attention: str
    success: str
    danger: str
    on_danger: str
    shadow: str


LIGHT: Final = Palette(
    canvas="#F7F7F5",
    sidebar="#F0F0EC",
    surface="#FFFFFF",
    elevated="#FFFFFF",
    sunken="#FFFFFF",
    border="#E6E5E0",
    border_strong="#D3D2CB",
    text="#1A1B1E",
    text_secondary="#55565A",
    text_muted="#696A64",
    accent="#0D7A68",
    accent_hover="#0B6B5B",
    accent_pressed="#095A4D",
    on_accent="#FFFFFF",
    attention="#8F5400",
    success="#2F7A45",
    danger="#B3404A",
    on_danger="#FFFFFF",
    shadow="#1A1B1E",
)

DARK: Final = Palette(
    canvas="#0E0F11",
    sidebar="#121316",
    surface="#16171A",
    elevated="#1D1E22",
    sunken="#111215",
    border="#26282D",
    border_strong="#34363C",
    text="#EDEDEC",
    text_secondary="#A6A6A1",
    text_muted="#8A8A85",
    accent="#5CCFB9",
    accent_hover="#74DAC6",
    accent_pressed="#4BBBA6",
    on_accent="#062A23",
    attention="#F0B45C",
    success="#7CC48A",
    danger="#EC8C93",
    on_danger="#2A0A0D",
    shadow="#000000",
)


@dataclass(frozen=True, slots=True)
class OverlayPalette:
    """The overlay is always dark: it sits over slides in dim rooms."""

    card: str = "#141518"
    card_alpha: float = 0.94
    hairline: str = "#FFFFFF"
    hairline_alpha: float = 0.09
    text: str = "#F5F5F3"
    text_secondary: str = "#A3A39E"
    text_muted: str = "#8E8E89"
    """Small status text: AA (4.5:1) on the card, so it holds up even when translucent."""
    accent: str = DARK.accent
    attention: str = DARK.attention
    track: str = "#2A2C31"


OVERLAY: Final = OverlayPalette()


@dataclass(frozen=True, slots=True)
class TypeScale:
    """Logical pixel sizes. Inter for everything but ``display*`` (Instrument Serif)."""

    micro: int = 11
    """Uppercase section labels, tracked out."""
    caption: int = 12
    small: int = 13
    body: int = 14
    body_large: int = 15
    heading: int = 17
    title: int = 22
    display: int = 40
    display_large: int = 64
    overlay_current: int = 34
    overlay_current_min: int = 16
    overlay_next: int = 16
    overlay_meta: int = 12


@dataclass(frozen=True, slots=True)
class LineHeight:
    tight: float = 1.2
    body: float = 1.5
    script: float = 1.6
    """Comfortable reading for script text."""


@dataclass(frozen=True, slots=True)
class Tracking:
    """Letter spacing in px."""

    display: float = -0.6
    title: float = -0.4
    heading: float = -0.2
    micro: float = 0.7


@dataclass(frozen=True, slots=True)
class Spacing:
    xxs: int = 2
    xs: int = 4
    sm: int = 8
    md: int = 12
    lg: int = 16
    xl: int = 24
    xxl: int = 32
    xxxl: int = 48
    huge: int = 64


@dataclass(frozen=True, slots=True)
class Radius:
    xs: int = 4
    sm: int = 6
    md: int = 8
    lg: int = 12
    xl: int = 16
    xxl: int = 20
    pill: int = 999


@dataclass(frozen=True, slots=True)
class Shadow:
    blur: int
    offset_y: int
    light_alpha: float
    dark_alpha: float


@dataclass(frozen=True, slots=True)
class Elevation:
    raised: Shadow = Shadow(blur=12, offset_y=2, light_alpha=0.06, dark_alpha=0.30)
    floating: Shadow = Shadow(blur=28, offset_y=10, light_alpha=0.12, dark_alpha=0.45)
    overlay: Shadow = Shadow(blur=36, offset_y=14, light_alpha=0.35, dark_alpha=0.55)


class Easing(Enum):
    STANDARD = "OutCubic"
    """Things arriving: fast start, gentle stop."""
    MOVE = "InOutCubic"
    """Things moving between two places."""
    EXIT = "InCubic"


@dataclass(frozen=True, slots=True)
class Motion:
    """Durations in ms, kept within 120–260 so nothing ever feels laggy."""

    fast: int = 120
    normal: int = 180
    slow: int = 240
    count_up: int = 650
    breathe: int = 2400
    """One full breath of the listening dot when it's quiet."""


TYPE: Final = TypeScale()
LINE: Final = LineHeight()
TRACK: Final = Tracking()
SPACE: Final = Spacing()
RADIUS: Final = Radius()
ELEVATION: Final = Elevation()
MOTION: Final = Motion()


def palette(mode: ThemeMode) -> Palette:
    return DARK if mode is ThemeMode.DARK else LIGHT


def rgba(color: str, alpha: float) -> str:
    """``#RRGGBB`` plus an alpha as a Qt stylesheet ``rgba()`` value."""
    r, g, b = (int(color[i : i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r}, {g}, {b}, {round(alpha * 255)})"


def mix(foreground: str, background: str, amount: float) -> str:
    """Blend ``foreground`` over ``background`` (0 = background, 1 = foreground)."""
    fg = [int(foreground[i : i + 2], 16) for i in (1, 3, 5)]
    bg = [int(background[i : i + 2], 16) for i in (1, 3, 5)]
    out = [round(b + (f - b) * amount) for f, b in zip(fg, bg, strict=True)]
    return "#" + "".join(f"{c:02X}" for c in out)


def contrast_ratio(foreground: str, background: str) -> float:
    """WCAG contrast ratio between two ``#RRGGBB`` colors."""

    def luminance(color: str) -> float:
        channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    lighter, darker = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)
