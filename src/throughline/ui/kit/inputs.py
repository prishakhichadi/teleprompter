"""Text inputs: select, search field, shortcut recorder and a comfortable text area."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QTextBlockFormat, QTextCursor
from PySide6.QtWidgets import QComboBox, QLineEdit, QSizePolicy, QTextEdit, QWidget

from throughline.ui.assets import paint_icon, ui_font
from throughline.ui.kit.buttons import shortcut_keys
from throughline.ui.theme import current, manager
from throughline.ui.tokens import LINE, RADIUS, SPACE, TYPE

if TYPE_CHECKING:
    from collections.abc import Mapping

    from PySide6.QtGui import QFocusEvent, QKeyEvent, QPaintEvent

CONTROL_HEIGHT: Final = 32


class Select(QComboBox):
    """A combo box with a Lucide chevron instead of the platform arrow."""

    def __init__(
        self, items: Mapping[Any, str] | None = None, current_value: object = None
    ) -> None:
        super().__init__()
        self.setMinimumHeight(CONTROL_HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        for value, text in (items or {}).items():
            self.addItem(text, value)
        if items:
            self.setCurrentIndex(max(self.findData(current_value), 0))
        manager().changed.connect(self.update)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = 14
        rect = QRectF(self.width() - SPACE.md - size, (self.height() - size) / 2, size, size)
        paint_icon(painter, "chevron-down", current().text_secondary, rect)


class SearchField(QLineEdit):
    """A line edit with a search icon and a clear button."""

    def __init__(self, placeholder: str = "Search", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "search")
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(True)
        self.setMinimumHeight(CONTROL_HEIGHT)
        self.setAccessibleName(placeholder)
        manager().changed.connect(self.update)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        size = 15
        rect = QRectF(SPACE.md - 1, (self.height() - size) / 2, size, size)
        paint_icon(painter, "search", current().text_muted, rect)


_MODIFIERS: Final = (
    (Qt.KeyboardModifier.ControlModifier, "<ctrl>"),
    (Qt.KeyboardModifier.AltModifier, "<alt>"),
    (Qt.KeyboardModifier.ShiftModifier, "<shift>"),
    (Qt.KeyboardModifier.MetaModifier, "<cmd>"),
)
_SPECIAL_KEYS: Final = {
    Qt.Key.Key_Right: "<right>",
    Qt.Key.Key_Left: "<left>",
    Qt.Key.Key_Up: "<up>",
    Qt.Key.Key_Down: "<down>",
    Qt.Key.Key_PageUp: "<page_up>",
    Qt.Key.Key_PageDown: "<page_down>",
    Qt.Key.Key_Space: "<space>",
    Qt.Key.Key_Return: "<enter>",
    Qt.Key.Key_Tab: "<tab>",
    **{getattr(Qt.Key, f"Key_F{n}"): f"<f{n}>" for n in range(1, 13)},
}
_MODIFIER_KEYS: Final = {
    Qt.Key.Key_Control,
    Qt.Key.Key_Alt,
    Qt.Key.Key_Shift,
    Qt.Key.Key_Meta,
    Qt.Key.Key_AltGr,
}


def pynput_combo(key: int, modifiers: Qt.KeyboardModifier) -> str | None:
    """Turn a key press into a global-hotkey string such as ``<ctrl>+<alt>+o``.

    Needs at least one modifier, so a stray letter can't become a global hotkey. On
    macOS Qt reports the Command key as ``Control`` and Control as ``Meta``; pynput
    names them ``<cmd>`` and ``<ctrl>``, so they are swapped back here.
    """
    from throughline.system import current_platform

    if key in _MODIFIER_KEYS:
        return None
    parts: list[str] = []
    mac = current_platform() == "darwin"
    for flag, name in _MODIFIERS:
        if modifiers & flag:
            if mac and name == "<ctrl>":
                name = "<cmd>"  # noqa: PLW2901
            elif mac and name == "<cmd>":
                name = "<ctrl>"  # noqa: PLW2901
            parts.append(name)
    if not parts:
        return None
    if key in _SPECIAL_KEYS:
        parts.append(_SPECIAL_KEYS[Qt.Key(key)])
    elif 0x20 < key < 0x7F:
        parts.append(chr(key).lower())
    else:
        return None
    return "+".join(parts)


class ShortcutEdit(QWidget):
    """Click, then press a key combination to record a global hotkey.

    ``text()`` and ``setText()`` use pynput's syntax so settings stay unchanged; the
    field shows the keys the way the OS draws them. Escape cancels, Backspace keeps
    the old value.
    """

    changed = Signal(str)

    def __init__(self, value: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._value = value
        self._recording = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFont(ui_font(TYPE.small, QFont.Weight.Medium))
        manager().changed.connect(self.update)

    def text(self) -> str:
        return self._value

    def setText(self, value: str) -> None:  # noqa: N802 - Qt-style API
        self._value = value
        self.update()

    @property
    def recording(self) -> bool:
        return self._recording

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(176, CONTROL_HEIGHT)

    def mousePressEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self._recording = True
        self.update()

    def focusOutEvent(self, event: QFocusEvent) -> None:  # noqa: N802 - Qt override
        self._recording = False
        self.update()
        super().focusOutEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        key = event.key()
        if not self._recording:
            if key in {Qt.Key.Key_Return, Qt.Key.Key_Space, Qt.Key.Key_Enter}:
                self._recording = True
                self.update()
                return
            super().keyPressEvent(event)
            return
        if key in {Qt.Key.Key_Escape, Qt.Key.Key_Backspace}:
            self._recording = False
            self.update()
            return
        combo = pynput_combo(key, event.modifiers())
        if combo:
            self._value = combo
            self._recording = False
            self.changed.emit(combo)
            self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        p = current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        border = p.accent if self.hasFocus() else p.border_strong
        painter.setPen(QPen(QColor(border), 1))
        painter.setBrush(QColor(p.sunken))
        painter.drawRoundedRect(rect, RADIUS.md, RADIUS.md)
        painter.setFont(self.font())
        inner = rect.adjusted(SPACE.md - 2, 0, -SPACE.md, 0)
        if self._recording:
            painter.setPen(QColor(p.accent))
            painter.drawText(inner, Qt.AlignmentFlag.AlignVCenter, "Press keys…")
            return
        if not self._value:
            painter.setPen(QColor(p.text_muted))
            painter.drawText(inner, Qt.AlignmentFlag.AlignVCenter, "Not set")
            return
        x = inner.left()
        metrics = painter.fontMetrics()
        for key in shortcut_keys(self._value):
            width = max(20, metrics.horizontalAdvance(key) + 12)
            cap = QRectF(x, (self.height() - 22) / 2, width, 22)
            fill = QColor(p.text)
            fill.setAlphaF(0.07)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(cap, RADIUS.xs, RADIUS.xs)
            painter.setPen(QColor(p.text))
            painter.drawText(cap, Qt.AlignmentFlag.AlignCenter, key)
            x += width + 4


class TextArea(QTextEdit):
    """Plain-text editing with a comfortable line height for scripts."""

    def __init__(self, placeholder: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptRichText(False)
        self.setPlaceholderText(placeholder)
        self.setFont(ui_font(TYPE.body_large))
        self.document().setDocumentMargin(SPACE.sm)
        self.textChanged.connect(self._apply_line_height)
        self._applying = False

    def toPlainText(self) -> str:  # noqa: N802 - Qt override
        return super().toPlainText()

    def _apply_line_height(self) -> None:
        if self._applying:
            return
        self._applying = True
        cursor = QTextCursor(self.document())
        cursor.select(QTextCursor.SelectionType.Document)
        block = QTextBlockFormat()
        block.setLineHeight(
            LINE.script * 100, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value
        )
        cursor.mergeBlockFormat(block)
        self._applying = False
