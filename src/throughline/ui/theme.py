"""Design tokens and the stylesheet built from them.

One calm palette in light and dark: warm off-white or deep ink surfaces,
a single teal accent, and an amber "attention" color that is never red,
so nothing on the overlay reads as an alarm mid-talk. Text colors meet
WCAG AA (4.5:1) on their surfaces; ``tests/ui/test_theme.py`` checks it.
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
    background: str
    surface: str
    surface_raised: str
    border: str
    text: str
    text_muted: str
    accent: str
    accent_text: str
    attention: str
    attention_soft: str
    success: str
    overlay_background: str
    overlay_text: str
    overlay_muted: str


LIGHT: Final = Palette(
    background="#F6F4EF",
    surface="#FFFFFF",
    surface_raised="#FBFAF7",
    border="#E3DFD6",
    text="#1D2321",
    text_muted="#5B6461",
    accent="#0F766E",
    accent_text="#FFFFFF",
    attention="#9A5B00",
    attention_soft="#FBF0DC",
    success="#2F6B3A",
    overlay_background="#14191A",
    overlay_text="#F3F1EC",
    overlay_muted="#A9B3B0",
)

DARK: Final = Palette(
    background="#111516",
    surface="#191E1F",
    surface_raised="#20272A",
    border="#2C3538",
    text="#ECEAE4",
    text_muted="#A3ADAA",
    accent="#5EC4B6",
    accent_text="#0B1213",
    attention="#E8B04B",
    attention_soft="#3A2E17",
    success="#7CC48A",
    overlay_background="#0E1213",
    overlay_text="#F3F1EC",
    overlay_muted="#A9B3B0",
)


@dataclass(frozen=True, slots=True)
class TypeScale:
    """Point sizes. The overlay sizes are chosen to be legible from ~1 m."""

    caption: int = 11
    body: int = 13
    subtitle: int = 15
    title: int = 20
    display: int = 28
    overlay_current: int = 26
    overlay_next: int = 15
    overlay_meta: int = 12


@dataclass(frozen=True, slots=True)
class Spacing:
    xs: int = 4
    sm: int = 8
    md: int = 12
    lg: int = 16
    xl: int = 24
    xxl: int = 32


@dataclass(frozen=True, slots=True)
class Radius:
    sm: int = 6
    md: int = 10
    lg: int = 16
    pill: int = 999


@dataclass(frozen=True, slots=True)
class Motion:
    """Durations in ms. All motion is skipped when the OS asks for reduced motion."""

    fast: int = 120
    normal: int = 220
    slow: int = 400


TYPE: Final = TypeScale()
SPACE: Final = Spacing()
RADIUS: Final = Radius()
MOTION: Final = Motion()
FONT_STACK: Final = (
    '"Inter", "SF Pro Text", "Segoe UI Variable", "Segoe UI", "Helvetica Neue", sans-serif'
)


def palette(mode: ThemeMode) -> Palette:
    return DARK if mode is ThemeMode.DARK else LIGHT


def stylesheet(mode: ThemeMode, scale: float = 1.0) -> str:
    """Application-wide Qt stylesheet built only from tokens."""
    p = palette(mode)

    def pt(size: int) -> int:
        return max(8, round(size * scale))

    return f"""
    QWidget {{
        background: {p.background}; color: {p.text};
        font-family: {FONT_STACK}; font-size: {pt(TYPE.body)}pt;
    }}
    QLabel {{ background: transparent; }}
    QLabel[role="display"] {{ font-size: {pt(TYPE.display)}pt; font-weight: 600; }}
    QLabel[role="title"] {{ font-size: {pt(TYPE.title)}pt; font-weight: 600; }}
    QLabel[role="subtitle"] {{ font-size: {pt(TYPE.subtitle)}pt; font-weight: 500; }}
    QLabel[role="muted"] {{ color: {p.text_muted}; }}
    QLabel[role="caption"] {{ color: {p.text_muted}; font-size: {pt(TYPE.caption)}pt; }}
    QFrame[role="card"] {{
        background: {p.surface}; border: 1px solid {p.border}; border-radius: {RADIUS.lg}px;
    }}
    QFrame[role="card"] QLabel, QFrame[role="card"] QCheckBox {{ background: transparent; }}
    QPushButton {{
        background: {p.surface}; color: {p.text}; border: 1px solid {p.border};
        border-radius: {RADIUS.md}px; padding: {SPACE.sm}px {SPACE.lg}px; min-height: 22px;
    }}
    QPushButton:hover {{ border-color: {p.accent}; }}
    QPushButton:focus {{ border: 2px solid {p.accent}; }}
    QPushButton:disabled {{ color: {p.text_muted}; border-color: {p.border}; }}
    QPushButton:checked {{
        background: {p.surface_raised}; color: {p.accent}; border: 2px solid {p.accent};
        font-weight: 600;
    }}
    QPushButton[variant="primary"] {{
        background: {p.accent}; color: {p.accent_text}; border: 2px solid {p.accent};
        font-weight: 600;
    }}
    QPushButton[variant="primary"]:focus {{ border: 2px solid {p.text}; }}
    QPushButton[variant="link"] {{
        background: transparent; border: none; color: {p.accent}; padding: 0;
    }}
    QLabel[role="badge"] {{
        background: {p.surface_raised}; border: 1px solid {p.border};
        border-radius: {RADIUS.pill}px; padding: 2px {SPACE.sm}px;
        font-size: {pt(TYPE.caption)}pt; color: {p.text_muted};
    }}
    QLabel[role="badge"][tone="attention"] {{
        background: {p.attention_soft}; color: {p.attention}; border-color: {p.attention};
    }}
    QLabel[role="badge"][tone="accent"] {{ color: {p.accent}; border-color: {p.accent}; }}
    QLineEdit, QPlainTextEdit, QTextBrowser, QComboBox, QSpinBox, QDoubleSpinBox {{
        background: {p.surface}; border: 1px solid {p.border}; border-radius: {RADIUS.sm}px;
        padding: {SPACE.xs}px {SPACE.sm}px; selection-background-color: {p.accent};
        selection-color: {p.accent_text};
    }}
    QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border: 2px solid {p.accent}; }}
    QListWidget, QTreeWidget {{
        background: {p.surface}; border: 1px solid {p.border}; border-radius: {RADIUS.md}px;
    }}
    QListWidget::item:selected, QTreeWidget::item:selected {{
        background: {p.attention_soft if mode is ThemeMode.LIGHT else p.surface_raised};
        color: {p.text};
    }}
    QProgressBar {{
        background: {p.surface_raised}; border: 1px solid {p.border};
        border-radius: {RADIUS.sm}px; text-align: center; height: 10px;
    }}
    QProgressBar::chunk {{ background: {p.accent}; border-radius: {RADIUS.sm}px; }}
    QTabWidget::pane {{ border: 1px solid {p.border}; border-radius: {RADIUS.md}px; }}
    QTabBar::tab {{ padding: {SPACE.sm}px {SPACE.lg}px; color: {p.text_muted}; }}
    QTabBar::tab:selected {{ color: {p.text}; border-bottom: 2px solid {p.accent}; }}
    QSlider::groove:horizontal {{ height: 4px; background: {p.border}; border-radius: 2px; }}
    QSlider::handle:horizontal {{
        background: {p.accent}; width: 16px; margin: -6px 0; border-radius: 8px;
    }}
    QToolTip {{ background: {p.surface_raised}; color: {p.text}; border: 1px solid {p.border}; }}
    """


def contrast_ratio(foreground: str, background: str) -> float:
    """WCAG contrast ratio between two ``#RRGGBB`` colors."""

    def luminance(color: str) -> float:
        channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    lighter, darker = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)
