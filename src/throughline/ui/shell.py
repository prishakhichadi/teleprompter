"""The main window's frame: a sidebar for navigation and an animated page stack."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from throughline.branding import APP_NAME
from throughline.ui.assets import display_font, paint_icon, ui_font
from throughline.ui.components import label
from throughline.ui.kit.buttons import Keycaps
from throughline.ui.kit.surfaces import StatusBadge
from throughline.ui.motion import Tween, animate_property, fade_in, reduced_motion
from throughline.ui.theme import current, manager
from throughline.ui.tokens import MOTION, RADIUS, SPACE, TYPE, mix

if TYPE_CHECKING:
    from PySide6.QtGui import QKeyEvent, QMouseEvent, QPaintEvent

SIDEBAR_WIDTH: Final = 228


class NavItem(QWidget):
    """One sidebar destination: icon, label, optional trailing count."""

    clicked = Signal()

    def __init__(self, icon: str, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._icon = icon
        self._text = text
        self._selected = False
        self._hover = Tween(self, MOTION.fast)
        self._hover.changed.connect(self.update)
        self._font = ui_font(TYPE.body, QFont.Weight.Medium)
        self.setFixedHeight(34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(text)
        manager().changed.connect(self.update)

    @property
    def text(self) -> str:
        return self._text

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self.setAccessibleDescription("Current page" if selected else "")
        self.update()

    def is_selected(self) -> bool:
        return self._selected

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802 - Qt override
        super().setEnabled(enabled)
        self.setCursor(Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor)
        self.update()

    def enterEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        self._hover.to(1.0)

    def leaveEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        self._hover.to(0.0)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self.isEnabled() and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if self.isEnabled() and event.key() in {
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
            Qt.Key.Key_Space,
        }:
            self.clicked.emit()
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        super().focusInEvent(event)  # type: ignore[arg-type]
        self.update()

    def focusOutEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        super().focusOutEvent(event)  # type: ignore[arg-type]
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        p = current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        enabled = self.isEnabled()
        rect = QRectF(self.rect()).adjusted(0, 1, 0, -1)
        fill = QColor(p.text)
        alpha = 0.075 if self._selected else 0.045 * self._hover.value
        fill.setAlphaF(alpha)
        painter.setPen(QPen(QColor(p.accent), 1.5) if self.hasFocus() else Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(rect, RADIUS.md, RADIUS.md)
        # Unavailable items use the muted tone (still AA), not a faded one that looks broken.
        color = p.text if self._selected else p.text_secondary if enabled else p.text_muted
        icon_color = p.accent if self._selected else color
        paint_icon(painter, self._icon, icon_color, QRectF(SPACE.md, rect.center().y() - 8, 16, 16))
        painter.setPen(QColor(color))
        painter.setFont(self._font)
        painter.drawText(
            QRectF(SPACE.md + 16 + SPACE.md - 2, rect.top(), rect.width(), rect.height()),
            Qt.AlignmentFlag.AlignVCenter,
            self._text,
        )


class _PaletteHint(QWidget):
    """A search-looking button at the top of the sidebar that opens the command palette."""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(32)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Search commands")
        self._hover = Tween(self, MOTION.fast)
        self._hover.changed.connect(self.update)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(SPACE.md + 16 + SPACE.sm, 0, SPACE.sm, 0)
        text = label("Jump to…", "small")
        text.setProperty("tone", "muted")
        layout.addWidget(text)
        layout.addStretch(1)
        layout.addWidget(Keycaps("Ctrl+K"))
        manager().changed.connect(self.update)

    def enterEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        self._hover.to(1.0)

    def leaveEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        self._hover.to(0.0)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if self.isEnabled() and event.key() in {
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
            Qt.Key.Key_Space,
        }:
            self.clicked.emit()
            return
        super().keyPressEvent(event)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        p = current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(p.accent if self.hasFocus() else p.border), 1))
        painter.setBrush(QColor(mix(p.text, p.surface, 0.03 * self._hover.value)))
        painter.drawRoundedRect(rect, RADIUS.md, RADIUS.md)
        paint_icon(
            painter, "search", p.text_muted, QRectF(SPACE.md - 1, rect.center().y() - 7, 14, 14)
        )


class Sidebar(QFrame):
    """App mark, command search, destinations, and a footer with privacy status."""

    navigate = Signal(str)
    palette_requested = Signal()
    settings_requested = Signal()
    feedback_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "sidebar")
        self.setFixedWidth(SIDEBAR_WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACE.md, SPACE.xl, SPACE.md, SPACE.lg)
        layout.setSpacing(SPACE.xxs)

        mark = QHBoxLayout()
        mark.setContentsMargins(SPACE.sm, 0, 0, 0)
        mark.setSpacing(SPACE.sm)
        mark.addWidget(_Mark())
        name = QLabel(APP_NAME)
        name.setFont(display_font(24))
        mark.addWidget(name)
        mark.addStretch(1)
        layout.addLayout(mark)
        layout.addSpacing(SPACE.lg)
        self.search = _PaletteHint()
        self.search.clicked.connect(self.palette_requested)
        layout.addWidget(self.search)
        layout.addSpacing(SPACE.lg)

        self._items: dict[str, NavItem] = {}
        for key, icon, text in (
            ("home", "layers", "Presentations"),
            ("editor", "file-text", "Script"),
            ("live", "audio-lines", "Live session"),
            ("report", "chart-column", "Report"),
        ):
            item = NavItem(icon, text)
            item.clicked.connect(lambda k=key: self.navigate.emit(k))
            self._items[key] = item
            layout.addWidget(item)
        layout.addStretch(1)

        settings = NavItem("settings", "Settings")
        settings.clicked.connect(self.settings_requested)
        feedback = NavItem("message-square-text", "Send feedback")
        feedback.clicked.connect(self.feedback_requested)
        layout.addWidget(settings)
        layout.addWidget(feedback)
        layout.addSpacing(SPACE.md)
        self.privacy = StatusBadge("Local only", "accent")
        privacy_row = QHBoxLayout()
        privacy_row.setContentsMargins(SPACE.sm, 0, 0, 0)
        privacy_row.addWidget(self.privacy)
        privacy_row.addStretch(1)
        layout.addLayout(privacy_row)
        self._settings_item = settings

    def item(self, key: str) -> NavItem:
        return self._items[key]

    def select(self, key: str) -> None:
        for name, item in self._items.items():
            item.set_selected(name == key)

    def set_available(self, key: str, available: bool) -> None:
        item = self._items[key]
        item.setEnabled(available)
        item.setVisible(available or key != "live")
        item.setToolTip("" if available else _UNAVAILABLE.get(key, ""))


_UNAVAILABLE: Final = {
    "editor": "Open a presentation to see its script",
    "report": "Finish a rehearsal to see its report",
}


class _Mark(QWidget):
    """The app mark: a teal thread running through three dots (the points of a talk)."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(22, 22)
        manager().changed.connect(self.update)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        p = current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p.accent))
        painter.drawRoundedRect(QRectF(0, 0, 22, 22), 6, 6)
        painter.setPen(
            QPen(QColor(p.on_accent), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        )
        painter.drawLine(QPoint(5, 11), QPoint(17, 11))
        painter.setBrush(QColor(p.on_accent))
        for x in (6, 11, 16):
            painter.drawEllipse(QRectF(x - 1.8, 11 - 1.8, 3.6, 3.6))


class AnimatedStack(QStackedWidget):
    """A page stack whose pages ease in (fade plus a short slide) when shown."""

    SLIDE_PX: Final = 14

    def show_page(self, page: QWidget, direction: int = 1) -> None:
        if page is self.currentWidget():
            return
        self.setCurrentWidget(page)
        if reduced_motion() or not self.isVisible():
            return
        end = page.pos()
        start = QPoint(end.x() + self.SLIDE_PX * direction, end.y())
        page.move(start)
        animate_property(page, b"pos", end, MOTION.slow, start=start)
        fade_in(page, MOTION.normal)


class PageHeader(QWidget):
    """A page title row: optional eyebrow, serif title, subtitle, trailing actions."""

    def __init__(
        self,
        title: str,
        subtitle: str = "",
        *,
        eyebrow: str = "",
        actions: list[QWidget] | None = None,
        title_px: int = TYPE.display,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(SPACE.lg)
        text = QVBoxLayout()
        text.setSpacing(SPACE.xs)
        self.eyebrow = label(eyebrow, "micro")
        self.eyebrow.setProperty("tone", "muted")
        self.eyebrow.setVisible(bool(eyebrow))
        text.addWidget(self.eyebrow)
        self.title = QLabel(title)
        self.title.setFont(display_font(title_px))
        self.title.setWordWrap(True)
        self.title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.title.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        text.addWidget(self.title)
        self.subtitle = label(subtitle, "secondary", wrap=True)
        self.subtitle.setVisible(bool(subtitle))
        text.addWidget(self.subtitle)
        row.addLayout(text, 1)
        for action in actions or []:
            row.addWidget(action, 0, Qt.AlignmentFlag.AlignBottom)

    def set_title(self, title: str) -> None:
        self.title.setText(title)

    def set_subtitle(self, subtitle: str) -> None:
        self.subtitle.setText(subtitle)
        self.subtitle.setVisible(bool(subtitle))

    def set_eyebrow(self, eyebrow: str) -> None:
        self.eyebrow.setText(eyebrow.upper())
        self.eyebrow.setVisible(bool(eyebrow))

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return super().sizeHint()
