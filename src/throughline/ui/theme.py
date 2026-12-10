"""The live theme: which palette is active, the app font, and the stylesheet.

Fonts are never set in the stylesheet. A stylesheet ``font-size`` overrides
``QWidget.setFont`` for every widget it matches, which is what made the overlay's
fitted text tiny before the redesign. Instead the application font is set once and
text roles apply their own ``QFont`` (see ``components.apply_role``). The stylesheet
only carries colours, borders and spacing, all from ``tokens``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QObject, Signal

from throughline.ui.assets import ui_font
from throughline.ui.tokens import (
    DARK,
    LIGHT,
    RADIUS,
    SPACE,
    TYPE,
    Palette,
    ThemeMode,
    contrast_ratio,
    palette,
    rgba,
)

if TYPE_CHECKING:
    from PySide6.QtWidgets import QApplication

__all__ = [
    "DARK",
    "LIGHT",
    "Palette",
    "ThemeManager",
    "ThemeMode",
    "contrast_ratio",
    "current",
    "manager",
    "palette",
    "stylesheet",
    "text_contrast_ok",
]

SCROLLBAR_PX: Final = 10


class ThemeManager(QObject):
    """Holds the active mode; custom-painted widgets listen to ``changed``."""

    changed = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._mode = ThemeMode.LIGHT

    @property
    def mode(self) -> ThemeMode:
        return self._mode

    @property
    def palette(self) -> Palette:
        return palette(self._mode)

    def apply(self, app: QApplication, mode: ThemeMode) -> None:
        self._mode = mode
        app.setFont(ui_font(TYPE.body))
        app.setStyleSheet(stylesheet(mode))
        self.changed.emit(self.palette)


_manager: ThemeManager | None = None


def manager() -> ThemeManager:
    global _manager  # noqa: PLW0603 - one theme per process
    if _manager is None:
        _manager = ThemeManager()
    return _manager


def current() -> Palette:
    return manager().palette


def stylesheet(mode: ThemeMode) -> str:
    """Application-wide stylesheet built only from tokens. Colours and shapes, no fonts."""
    p = palette(mode)
    dark = mode is ThemeMode.DARK
    focus = rgba(p.accent, 0.55)
    selection = rgba(p.accent, 0.28 if dark else 0.18)
    hover_fill = rgba(p.text, 0.06 if dark else 0.045)
    handle = p.elevated if dark else "#FFFFFF"
    return f"""
    QMainWindow, QDialog {{ background: {p.canvas}; }}
    QWidget {{ color: {p.text}; selection-background-color: {selection};
        selection-color: {p.text}; }}
    QLabel {{ background: transparent; }}
    QLabel[tone="secondary"] {{ color: {p.text_secondary}; }}
    QLabel[tone="muted"] {{ color: {p.text_muted}; }}
    QLabel[tone="accent"] {{ color: {p.accent}; }}
    QLabel[tone="attention"] {{ color: {p.attention}; }}
    QLabel[tone="danger"] {{ color: {p.danger}; }}
    QLabel[tone="success"] {{ color: {p.success}; }}

    QFrame[role="card"] {{
        background: {p.surface}; border: 1px solid {p.border}; border-radius: {RADIUS.xl}px;
    }}
    QFrame[role="panel"] {{ background: {p.surface}; border: none; }}
    QFrame[role="sidebar"] {{ background: {p.sidebar}; border: none;
        border-right: 1px solid {p.border}; }}
    QFrame[role="divider"] {{ background: {p.border}; border: none; max-height: 1px; }}
    QFrame[role="vdivider"] {{ background: {p.border}; border: none; max-width: 1px; }}

    QLabel[role="badge"] {{
        background: {rgba(p.text, 0.06)}; color: {p.text_secondary};
        border-radius: {RADIUS.pill}px; padding: 2px {SPACE.sm}px;
    }}
    QLabel[role="badge"][tone="accent"] {{ background: {rgba(p.accent, 0.14)};
        color: {p.accent}; }}
    QLabel[role="badge"][tone="attention"] {{ background: {rgba(p.attention, 0.14)};
        color: {p.attention}; }}
    QLabel[role="badge"][tone="success"] {{ background: {rgba(p.success, 0.14)};
        color: {p.success}; }}

    QPushButton {{
        background: {p.surface}; color: {p.text}; border: 1px solid {p.border_strong};
        border-radius: {RADIUS.md}px; padding: 0 {SPACE.md + 2}px; min-height: 30px;
    }}
    QPushButton:hover {{ background: {p.elevated}; border-color: {p.text_muted}; }}
    QPushButton:pressed {{ background: {hover_fill}; }}
    QPushButton:focus {{ border-color: {p.accent}; }}
    QPushButton:disabled {{ color: {p.text_muted}; border-color: {p.border}; }}
    QPushButton:checked {{ background: {rgba(p.accent, 0.14)}; color: {p.accent};
        border-color: {p.accent}; }}
    QPushButton[variant="primary"] {{ background: {p.accent}; color: {p.on_accent};
        border-color: {p.accent}; }}
    QPushButton[variant="primary"]:hover {{ background: {p.accent_hover}; }}
    QPushButton[variant="primary"]:pressed {{ background: {p.accent_pressed}; }}
    QPushButton[variant="link"], QPushButton[variant="ghost"] {{
        background: transparent; border-color: transparent; color: {p.text_secondary};
    }}
    QPushButton[variant="link"]:hover, QPushButton[variant="ghost"]:hover {{
        background: {hover_fill}; color: {p.text};
    }}

    QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background: {p.sunken}; color: {p.text}; border: 1px solid {p.border_strong};
        border-radius: {RADIUS.md}px; padding: 0 {SPACE.md - 2}px; min-height: 30px;
    }}
    QPlainTextEdit, QTextEdit {{ padding: {SPACE.sm}px {SPACE.md - 2}px; }}
    QLineEdit:hover, QPlainTextEdit:hover, QComboBox:hover {{ border-color: {p.text_muted}; }}
    QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus,
    QComboBox:on {{ border: 1px solid {p.accent}; }}
    QLineEdit:disabled, QComboBox:disabled {{ color: {p.text_muted}; background: {p.canvas};
        border-color: {p.border}; }}
    QLineEdit[role="search"] {{ padding-left: 32px; }}
    QLineEdit[role="bare"], QPlainTextEdit[role="bare"] {{
        background: transparent; border: none; padding: 0;
    }}
    QComboBox::drop-down {{ border: none; width: 28px; }}
    QComboBox::down-arrow {{ image: none; width: 0; height: 0; }}
    QComboBox QAbstractItemView {{
        background: {p.elevated}; border: 1px solid {p.border}; border-radius: {RADIUS.md}px;
        padding: {SPACE.xs}px; outline: none; selection-background-color: {selection};
    }}
    QComboBox QAbstractItemView::item {{ min-height: 28px; padding: 0 {SPACE.sm}px;
        border-radius: {RADIUS.sm}px; }}

    QScrollArea {{ background: transparent; border: none; }}
    QWidget#scroll-body {{ background: transparent; }}
    QScrollBar:vertical {{ background: transparent; width: {SCROLLBAR_PX}px; margin: 2px; }}
    QScrollBar:horizontal {{ background: transparent; height: {SCROLLBAR_PX}px; margin: 2px; }}
    QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
        background: {rgba(p.text, 0.18)}; border-radius: 3px; min-height: 32px; min-width: 32px;
    }}
    QScrollBar::handle:hover {{ background: {rgba(p.text, 0.32)}; }}
    QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
        background: none; border: none; width: 0; height: 0;
    }}

    QSlider {{ min-height: 24px; background: transparent; }}
    QSlider::groove:horizontal {{ height: 4px; background: {p.border_strong};
        border-radius: 2px; }}
    QSlider::sub-page:horizontal {{ background: {p.accent}; border-radius: 2px; }}
    QSlider::handle:horizontal {{
        background: {handle}; border: 1px solid {p.border_strong};
        width: 16px; height: 16px; margin: -7px 0; border-radius: 9px;
    }}
    QSlider::handle:horizontal:hover {{ border-color: {p.accent}; }}
    QSlider:focus::handle:horizontal {{ border: 2px solid {focus}; }}

    QCheckBox {{ spacing: {SPACE.sm}px; background: transparent; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: {RADIUS.xs}px;
        border: 1px solid {p.border_strong}; background: {p.sunken}; }}
    QCheckBox::indicator:checked {{ background: {p.accent}; border-color: {p.accent}; }}

    QToolTip {{
        background: {p.elevated}; color: {p.text}; border: 1px solid {p.border};
        border-radius: {RADIUS.sm}px; padding: {SPACE.xs + 1}px {SPACE.sm}px;
    }}
    QMenu {{ background: {p.elevated}; border: 1px solid {p.border};
        border-radius: {RADIUS.md}px; padding: {SPACE.xs}px; }}
    QMenu::item {{ padding: 6px {SPACE.md}px; border-radius: {RADIUS.sm}px; }}
    QMenu::item:selected {{ background: {hover_fill}; }}

    QListView, QTreeView, QListWidget, QTreeWidget {{ background: transparent; border: none;
        outline: none; }}
    QListView::item:hover, QListWidget::item:hover {{ background: {hover_fill}; }}
    QListView::item:selected, QListWidget::item:selected {{ background: {selection};
        color: {p.text}; }}
    QTreeView::item {{ min-height: 30px; }}

    QTabWidget::pane {{ border: none; }}
    QTabBar::tab {{ background: transparent; color: {p.text_secondary};
        padding: {SPACE.sm}px {SPACE.md}px; border: none; }}
    QTabBar::tab:selected {{ color: {p.text}; border-bottom: 2px solid {p.accent}; }}
    QProgressBar {{ background: {p.border}; border: none; border-radius: 3px; max-height: 6px;
        color: transparent; }}
    QProgressBar::chunk {{ background: {p.accent}; border-radius: 3px; }}
    QTextBrowser {{ background: transparent; border: none; }}
    """


def text_contrast_ok(p: Palette) -> bool:
    """True when every text role meets WCAG AA on every surface it can sit on."""
    surfaces = (p.canvas, p.sidebar, p.surface, p.elevated, p.sunken)
    texts = (p.text, p.text_secondary, p.text_muted, p.accent, p.attention, p.danger)
    return all(contrast_ratio(t, s) >= 4.5 for t in texts for s in surfaces)


_PALETTES: Final = (LIGHT, DARK)
