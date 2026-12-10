"""The presenter overlay: glanceable, calm, and out of the way.

* Current point in large type; the next point as a quiet second line.
* Missed points appear as a small amber pill ("2 to revisit"), never a red
  flash. Expanded view lists them; rehearsal mode also shows the transcript.
* A ghost recovery card fades in for skipped sections and clears itself when
  the presenter covers the points or after ~25 s.
* Drag to move, corner grip to resize, snaps to screen edges, remembers its
  place. Click-through mode lets clicks fall through to the slides.
"""

from __future__ import annotations

import html
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QSizeGrip,
    QVBoxLayout,
    QWidget,
)

from throughline.ui.components import FitLabel
from throughline.ui.overlay_model import GHOST_VISIBLE_S, Indicator, OverlayState
from throughline.ui.tokens import MOTION, OVERLAY, RADIUS, SPACE, TYPE, rgba

if TYPE_CHECKING:
    from PySide6.QtGui import QKeyEvent, QMouseEvent, QPaintEvent

SNAP_DISTANCE_PX: Final = 24
RESIZE_SETTLE_MS: Final = 400
MAX_EXPANDED_MISSED: Final = 4

_INDICATOR_COLORS: Final = {
    Indicator.PREPARING: OVERLAY.text_secondary,
    Indicator.LISTENING: OVERLAY.accent,
    Indicator.PAUSED: OVERLAY.text_secondary,
    Indicator.UNSURE: OVERLAY.attention,
    Indicator.OFF_SCRIPT: OVERLAY.text_secondary,
    Indicator.ERROR: OVERLAY.attention,
}


@dataclass(frozen=True, slots=True)
class OverlayOptions:
    opacity: float = 0.92
    compact: bool = False
    click_through: bool = False
    text_scale: float = 1.0
    rehearsal: bool = True
    reduced_motion: bool = False
    privacy_label: str = "Local only"


class OverlayWindow(QWidget):
    """Frameless, always-on-top, translucent overlay window."""

    geometry_committed = Signal(QRect, str)
    """Emitted after the user finishes moving or resizing: (geometry, screen name)."""
    navigate = Signal(int)
    """+1 / -1 from the overlay's own keyboard shortcuts (when it has focus)."""

    def __init__(self, options: OverlayOptions, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._options = options
        self._state = OverlayState()
        self._drag_offset: QPoint | None = None
        self.setWindowTitle("Throughline overlay")
        self.setAccessibleName("Presentation overlay")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self._apply_flags()
        self.setWindowOpacity(options.opacity)
        self.setMinimumSize(280, 96)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._build()
        self._ghost_timer = QTimer(self)
        self._ghost_timer.setSingleShot(True)
        self._ghost_timer.timeout.connect(self._hide_ghost)
        self._resize_commit = QTimer(self)
        self._resize_commit.setSingleShot(True)
        self._resize_commit.setInterval(RESIZE_SETTLE_MS)
        self._resize_commit.timeout.connect(self._commit_geometry)

    # ------------------------------------------------------------------ layout

    def _font_px(self, points: int) -> int:
        return round(points * self._options.text_scale * 1.333)

    def _styled(self, text: str, size: int, color: str, *, weight: int = 400) -> QLabel:
        widget = QLabel(text)
        widget.setWordWrap(True)
        widget.setTextFormat(Qt.TextFormat.PlainText)  # script text is never markup
        widget.setStyleSheet(
            f"color: {color}; font-size: {self._font_px(size)}px; font-weight: {weight};"
            "background: transparent;"
        )
        return widget

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(SPACE.xl, SPACE.lg, SPACE.xl, SPACE.md)
        root.setSpacing(SPACE.sm)

        meta = QHBoxLayout()
        meta.setSpacing(SPACE.sm)
        self._dot = QLabel()
        self._dot.setFixedSize(10, 10)
        self._status = self._styled("", TYPE.overlay_meta, OVERLAY.text_secondary)
        self._slide = self._styled("", TYPE.overlay_meta, OVERLAY.text_secondary)
        self._missed_pill = self._styled("", TYPE.overlay_meta, OVERLAY.attention, weight=600)
        self._missed_pill.setVisible(False)
        self._privacy = self._styled(
            self._options.privacy_label, TYPE.overlay_meta, OVERLAY.text_secondary
        )
        for widget in (self._dot, self._status, self._slide):
            meta.addWidget(widget)
        meta.addStretch(1)
        meta.addWidget(self._missed_pill)
        meta.addWidget(self._privacy)
        root.addLayout(meta)

        self._current = FitLabel(
            self._font_px(TYPE.overlay_current), self._font_px(TYPE.overlay_next)
        )
        self._current.setTextFormat(Qt.TextFormat.PlainText)
        self._current.setText("Start speaking. Throughline will follow along.")
        self._current.setStyleSheet(
            f"color: {OVERLAY.text}; font-weight: 600; background: transparent;"
        )
        self._current.setAccessibleName("Current point")
        root.addWidget(self._current, 1)
        self._next = self._styled("", TYPE.overlay_next, OVERLAY.text_secondary)
        self._next.setAccessibleName("Next point")
        root.addWidget(self._next)

        self._ghost = self._styled("", TYPE.overlay_next, OVERLAY.text)
        self._ghost.setTextFormat(Qt.TextFormat.RichText)  # lines are escaped in _render
        self._ghost.setStyleSheet(
            self._ghost.styleSheet() + f"background: {rgba(OVERLAY.attention, 0.14)};"
            f"border-left: 3px solid {OVERLAY.attention};"
            f"border-radius: {RADIUS.sm}px; padding: {SPACE.sm}px {SPACE.md}px;"
        )
        self._ghost.setVisible(False)
        self._ghost_effect = QGraphicsOpacityEffect(self._ghost)
        self._ghost.setGraphicsEffect(self._ghost_effect)
        root.addWidget(self._ghost)

        self._details = self._styled("", TYPE.overlay_meta, OVERLAY.text_secondary)
        self._details.setVisible(False)
        root.addWidget(self._details)

        grip_row = QHBoxLayout()
        grip_row.addStretch(1)
        self._grip = QSizeGrip(self)
        self._grip.setFixedSize(14, 14)
        grip_row.addWidget(self._grip)
        root.addLayout(grip_row)
        self._render()

    def _apply_flags(self) -> None:
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        if self._options.click_through:
            flags |= Qt.WindowType.WindowTransparentForInput
        self.setWindowFlags(flags)

    # ------------------------------------------------------------------ public API

    @property
    def state(self) -> OverlayState:
        return self._state

    @property
    def options(self) -> OverlayOptions:
        return self._options

    def set_state(self, state: OverlayState, now: float) -> None:
        ghost_was_visible = self._ghost.isVisible()
        self._state = state
        self._render()
        if state.ghost_visible(now) and not ghost_was_visible:
            self._show_ghost(state.ghost_until - now)
        elif not state.ghost_lines and ghost_was_visible:
            self._hide_ghost()

    def set_options(self, options: OverlayOptions) -> None:
        flags_changed = options.click_through != self._options.click_through
        rebuild = (
            options.text_scale != self._options.text_scale
            or options.privacy_label != self._options.privacy_label
        )
        self._options = options
        self.setWindowOpacity(options.opacity)
        if flags_changed:
            visible = self.isVisible()
            self._apply_flags()
            if visible:
                self.show()
        if rebuild:
            self._privacy.setText(options.privacy_label)
            self._current.set_limits(
                self._font_px(TYPE.overlay_current), self._font_px(TYPE.overlay_next)
            )
        self._render()

    def place(self, geometry: QRect | None, screen_name: str | None) -> None:
        """Restore a saved geometry, or default to the top centre of a screen."""
        screen = next(
            (s for s in QGuiApplication.screens() if s.name() == screen_name),
            QGuiApplication.primaryScreen(),
        )
        if geometry is not None and screen.availableGeometry().intersects(geometry):
            self.setGeometry(geometry)
            return
        area = screen.availableGeometry()
        width = min(geometry.width() if geometry else 560, area.width())
        height = geometry.height() if geometry else 168
        self.setGeometry(area.center().x() - width // 2, area.top() + SPACE.xl, width, height)

    # ------------------------------------------------------------------ rendering

    def _render(self) -> None:
        state, options = self._state, self._options
        color = _INDICATOR_COLORS[state.indicator]
        self._dot.setStyleSheet(f"background: {color}; border-radius: 5px;")
        self._status.setText(state.indicator.label)
        self._slide.setText(f"·  {state.slide_label}" if state.slide_label else "")
        if state.current:
            self._current.setText(state.current)
        self._next.setText(f"Next: {state.upcoming}" if state.upcoming else "")
        self._next.setVisible(bool(state.upcoming) and not options.compact)
        count = state.missed_count
        self._missed_pill.setVisible(count > 0)
        self._missed_pill.setText(f"{count} to revisit" if count else "")
        self._missed_pill.setAccessibleName(f"{count} points to revisit")

        details: list[str] = []
        if not options.compact and options.rehearsal:
            details += [
                f"• Slide {m.slide_number}: {m.text}" for m in state.missed[-MAX_EXPANDED_MISSED:]
            ]
            if state.transcript:
                details.append(f"“…{state.transcript}”")
        if state.message and state.indicator in {Indicator.ERROR, Indicator.PREPARING}:
            details.insert(0, state.message)
        self._details.setText("\n".join(details))
        self._details.setVisible(bool(details))
        if state.ghost_lines:
            lines = "<br>".join(f"↩ {html.escape(line)}" for line in state.ghost_lines)
            source = html.escape(f"{state.ghost_provider} summary")
            self._ghost.setText(
                f"{lines}<br><span style='color:{OVERLAY.text_secondary}; font-size:small'>"
                f"{source}</span>"
            )

    def _show_ghost(self, seconds: float) -> None:
        self._ghost.setVisible(True)
        self._ghost_timer.start(max(1, int(min(seconds, GHOST_VISIBLE_S) * 1000)))
        if self._options.reduced_motion:
            self._ghost_effect.setOpacity(1.0)
            return
        animation = QPropertyAnimation(self._ghost_effect, b"opacity", self)
        animation.setDuration(MOTION.slow)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)

    def _hide_ghost(self) -> None:
        self._ghost_timer.stop()
        self._ghost.setVisible(False)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(self.rect().adjusted(1, 1, -1, -1), RADIUS.lg, RADIUS.lg)
        painter.fillPath(path, QColor(OVERLAY.card))
        painter.setPen(QColor(OVERLAY.track))
        painter.drawPath(path)

    # ------------------------------------------------------------------ interaction

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._drag_offset is not None:
            self._drag_offset = None
            self._snap_to_edges()
            self._commit_geometry()
            event.accept()

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        self.set_options(replace(self._options, compact=not self._options.compact))
        event.accept()

    def resizeEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)  # type: ignore[arg-type]
        if self.isVisible() and self._grip.underMouse():
            self._resize_commit.start()  # save once the resize settles, not per pixel

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        key = event.key()
        if key in {Qt.Key.Key_Right, Qt.Key.Key_Down, Qt.Key.Key_PageDown}:
            self.navigate.emit(+1)
        elif key in {Qt.Key.Key_Left, Qt.Key.Key_Up, Qt.Key.Key_PageUp}:
            self.navigate.emit(-1)
        elif key == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)

    def _snap_to_edges(self) -> None:
        screen = self.screen() or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        frame = self.frameGeometry()
        x, y = frame.x(), frame.y()
        if abs(frame.left() - area.left()) <= SNAP_DISTANCE_PX:
            x = area.left()
        elif abs(frame.right() - area.right()) <= SNAP_DISTANCE_PX:
            x = area.right() - frame.width() + 1
        if abs(frame.top() - area.top()) <= SNAP_DISTANCE_PX:
            y = area.top()
        elif abs(frame.bottom() - area.bottom()) <= SNAP_DISTANCE_PX:
            y = area.bottom() - frame.height() + 1
        self.move(x, y)

    def _commit_geometry(self) -> None:
        screen = self.screen() or QGuiApplication.primaryScreen()
        self.geometry_committed.emit(self.geometry(), screen.name())
