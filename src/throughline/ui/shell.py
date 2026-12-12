"""The main window's frame: a sidebar for navigation and an animated page stack."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QBoxLayout,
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
from throughline.ui.tokens import (
    BRAND_GRADIENT,
    DARK,
    MOTION,
    RADIUS,
    SPACE,
    TYPE,
    ThemeMode,
    mix,
)

if TYPE_CHECKING:
    from PySide6.QtGui import QKeyEvent, QMouseEvent, QPaintEvent, QResizeEvent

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
        name.setFont(display_font(19))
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
    """The app mark: a thread running through three points of a talk, on a
    lilac-to-periwinkle tile."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(22, 22)
        manager().changed.connect(self.update)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        paint_mark(painter, QRectF(0, 0, 22, 22))


def paint_mark(painter: QPainter, rect: QRectF) -> None:
    """The mark in ``rect``, drawn on a 22-unit grid scaled to fit (the app icon
    uses the same drawing at 1024 px)."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(rect.topLeft())
    painter.scale(rect.width() / 22, rect.height() / 22)
    painter.setPen(Qt.PenStyle.NoPen)
    tile = QLinearGradient(0, 0, 22, 22)
    tile.setColorAt(0.0, QColor(BRAND_GRADIENT[0]))
    tile.setColorAt(1.0, QColor(BRAND_GRADIENT[1]))
    painter.setBrush(tile)
    painter.drawRoundedRect(QRectF(0, 0, 22, 22), 6, 6)
    ink = QColor(DARK.on_accent)
    # The thread dips through the middle point: a talk that keeps its line.
    thread = QPainterPath(QPointF(4.5, 13))
    thread.cubicTo(QPointF(8, 13), QPointF(8, 9), QPointF(11, 9))
    thread.cubicTo(QPointF(14, 9), QPointF(14, 13), QPointF(17.5, 13))
    painter.setPen(QPen(ink, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(thread)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(ink)
    for x, y in ((5, 13), (11, 9), (17, 13)):
        painter.drawEllipse(QRectF(x - 1.9, y - 1.9, 3.8, 3.8))
    painter.restore()


def app_icon() -> QIcon:
    """The mark as a window icon, on the same grid as the packaged app's icon
    (an 824 px tile on a 1024 px canvas), at the sizes desktops ask for."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256, 512):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        tile = size * 824 / 1024
        margin = (size - tile) / 2
        painter = QPainter(pixmap)
        paint_mark(painter, QRectF(margin, margin, tile, tile))
        painter.end()
        icon.addPixmap(pixmap)
    return icon


class Backdrop(QWidget):
    """The canvas behind the pages: a faint dot grid under a soft frosted glow.

    The grid is the only texture in the app and fades out toward the bottom, so
    it never competes with content; the glow sits behind the page header.
    """

    GRID_PX: Final = 22

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        manager().changed.connect(self.update)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        paint_frost(painter, QRectF(self.rect()))


def paint_frost(painter: QPainter, rect: QRectF, grid_px: int = Backdrop.GRID_PX) -> None:
    """The canvas, a soft lilac glow from the top right and a dot grid fading down."""
    p = current()
    dark = manager().mode is ThemeMode.DARK
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.fillRect(rect, QColor(p.canvas))

    centre = QPointF(rect.width() * 0.78, -rect.height() * 0.1)
    glow = QRadialGradient(centre, rect.width() * 0.7)
    for stop, color, alpha in (
        (0.0, BRAND_GRADIENT[0], 0.16 if dark else 0.20),
        (0.45, BRAND_GRADIENT[1], 0.05 if dark else 0.07),
        (1.0, BRAND_GRADIENT[1], 0.0),
    ):
        tint = QColor(color)
        tint.setAlphaF(alpha)
        glow.setColorAt(stop, tint)
    painter.fillRect(rect, glow)

    dot = QColor(p.text)
    painter.setPen(Qt.PenStyle.NoPen)
    fade_end = rect.height() * 0.55
    for row in range(int(fade_end // grid_px) + 1):
        y = grid_px / 2 + row * grid_px
        strength = max(0.0, 1.0 - y / fade_end)
        dot.setAlphaF((0.07 if dark else 0.09) * strength)
        painter.setBrush(dot)
        for col in range(int(rect.width() // grid_px) + 1):
            painter.drawEllipse(QPointF(grid_px / 2 + col * grid_px, y), 0.9, 0.9)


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
    """A page title row: optional eyebrow, bold title, subtitle, trailing actions."""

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
        self._row = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(SPACE.lg)
        row = self._row
        text = QVBoxLayout()
        text.setSpacing(SPACE.xs)
        self.eyebrow = label(eyebrow, "micro")
        self.eyebrow.setProperty("tone", "accent")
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
        self.action_bar = QWidget()
        buttons = QHBoxLayout(self.action_bar)
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(SPACE.sm)
        for action in actions or []:
            buttons.addWidget(action)
        self.action_bar.setVisible(bool(actions))
        row.addWidget(self.action_bar, 0, Qt.AlignmentFlag.AlignBottom)
        self._stacked = False

    @property
    def stacked(self) -> bool:
        return self._stacked

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._place_actions(event.size().width())

    def _place_actions(self, width: int) -> None:
        """Buttons beside the title, or under it when the title needs the room.

        Beside it in a narrow window, the buttons left the title a thin column
        that wrapped every word. They move under it once the room left beside them
        is less than the title needs, up to 60 % of the width, so a title too long
        for one line anyway doesn't push them down at every size.
        """
        if not self.action_bar.isVisibleTo(self) or width <= 0:
            return
        room = width - self.action_bar.sizeHint().width() - self._row.spacing()
        wanted = min(self.title.sizeHint().width(), width * 0.6)
        stacked = room < wanted
        if stacked != self._stacked:
            self._stacked = stacked
            self._row.setDirection(
                QBoxLayout.Direction.TopToBottom if stacked else QBoxLayout.Direction.LeftToRight
            )
            self._row.setAlignment(
                self.action_bar,
                Qt.AlignmentFlag.AlignLeft if stacked else Qt.AlignmentFlag.AlignBottom,
            )

    def set_title(self, title: str) -> None:
        self.title.setText(title)
        self._place_actions(self.width())

    def set_subtitle(self, subtitle: str) -> None:
        self.subtitle.setText(subtitle)
        self.subtitle.setVisible(bool(subtitle))

    def set_eyebrow(self, eyebrow: str) -> None:
        self.eyebrow.setText(eyebrow.upper())
        self.eyebrow.setVisible(bool(eyebrow))

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return super().sizeHint()
