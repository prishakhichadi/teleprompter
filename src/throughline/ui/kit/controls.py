"""Toggle switch, segmented control and a slider that shows its value."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSlider,
    QStyle,
    QStyleOptionSlider,
    QStylePainter,
    QWidget,
)

from throughline.ui.assets import paint_icon, ui_font
from throughline.ui.motion import Tween
from throughline.ui.theme import current, manager
from throughline.ui.tokens import MOTION, RADIUS, SPACE, TYPE, Easing, ThemeMode, mix

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from PySide6.QtGui import QFocusEvent, QKeyEvent, QMouseEvent, QPaintEvent

TRACK_W: Final = 34
TRACK_H: Final = 20


class Toggle(QAbstractButton):
    """An on/off switch. Same API as a checkable button: ``isChecked``/``toggled``."""

    def __init__(
        self, checked: bool = False, *, accessible_name: str = "", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        if accessible_name:
            self.setAccessibleName(accessible_name)
        self._knob = Tween(self, MOTION.normal, Easing.MOVE, 1.0 if checked else 0.0)
        self._knob.changed.connect(self.update)
        self.toggled.connect(lambda on: self._knob.to(1.0 if on else 0.0))
        manager().changed.connect(self.update)

    def setChecked(self, checked: bool) -> None:  # noqa: N802 - Qt override
        super().setChecked(checked)
        if hasattr(self, "_knob") and not self.isVisible():
            self._knob.jump(1.0 if checked else 0.0)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(TRACK_W + 6, TRACK_H + 6)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        p = current()
        t = self._knob.value
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            painter.setOpacity(0.45)
        track = QRectF(3, 3, TRACK_W, TRACK_H)
        if self.hasFocus():
            ring = QColor(p.accent)
            ring.setAlphaF(0.5)
            painter.setPen(QPen(ring, 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(track.adjusted(-2, -2, 2, 2), TRACK_H / 2 + 2, TRACK_H / 2 + 2)
        off = p.border_strong
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(mix(p.accent, off, t)))
        painter.drawRoundedRect(track, TRACK_H / 2, TRACK_H / 2)
        knob = TRACK_H - 4
        x = track.left() + 2 + t * (TRACK_W - knob - 4)
        shadow = QColor(0, 0, 0, 40)
        painter.setBrush(shadow)
        painter.drawEllipse(QRectF(x, track.top() + 2.6, knob, knob))
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QRectF(x, track.top() + 2, knob, knob))


class SegmentedControl(QWidget):
    """Two to four mutually exclusive options with a sliding selection pill.

    Arrow keys move between options; ``changed`` carries the new index.
    """

    changed = Signal(int)

    def __init__(
        self,
        options: Sequence[str],
        current_index: int = 0,
        *,
        icons: Sequence[str | None] | None = None,
        accessible_name: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._options = list(options)
        self._icons = list(icons) if icons else [None] * len(self._options)
        self._index = current_index
        self._hover = -1
        self._font = ui_font(TYPE.small, QFont.Weight.Medium)
        self._slide = Tween(self, MOTION.normal, Easing.MOVE, float(current_index))
        self._slide.changed.connect(self.update)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(accessible_name or " / ".join(self._options))
        manager().changed.connect(self.update)

    def current_index(self) -> int:
        return self._index

    def set_current_index(self, index: int, *, animate: bool = True) -> None:
        if not 0 <= index < len(self._options):
            return
        changed = index != self._index
        self._index = index
        if animate and self.isVisible():
            self._slide.to(float(index))
        else:
            self._slide.jump(float(index))
        self.setAccessibleDescription(self._options[index])
        if changed:
            self.changed.emit(index)

    def _segment_width(self) -> float:
        metrics = QFontMetricsF(self._font)
        widest = max(metrics.horizontalAdvance(o) for o in self._options)
        has_icon = any(self._icons)
        return widest + 2 * SPACE.md + (16 + SPACE.xs + 2 if has_icon else 0)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(round(self._segment_width() * len(self._options) + 6), 32)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return self.sizeHint()

    def _index_at(self, x: float) -> int:
        index = int((x - 3) // self._segment_width())
        return max(0, min(len(self._options) - 1, index))

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        self._hover = self._index_at(event.position().x())
        self.update()

    def leaveEvent(self, event: object) -> None:  # noqa: N802 - Qt override
        self._hover = -1
        self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        self.set_current_index(self._index_at(event.position().x()))

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.key() in {Qt.Key.Key_Right, Qt.Key.Key_Down}:
            self.set_current_index(min(self._index + 1, len(self._options) - 1))
        elif event.key() in {Qt.Key.Key_Left, Qt.Key.Key_Up}:
            self.set_current_index(max(self._index - 1, 0))
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event: QFocusEvent) -> None:  # noqa: N802 - Qt override
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event: QFocusEvent) -> None:  # noqa: N802 - Qt override
        super().focusOutEvent(event)
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        p = current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        well = QColor(p.text)
        well.setAlphaF(0.06)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(well)
        painter.drawRoundedRect(outer, RADIUS.md + 1, RADIUS.md + 1)
        width = self._segment_width()
        pill = QRectF(3 + self._slide.value * width, 3, width, self.height() - 6)
        if self.hasFocus():
            ring = QColor(p.accent)
            ring.setAlphaF(0.5)
            painter.setPen(QPen(ring, 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(outer.adjusted(1, 1, -1, -1), RADIUS.md, RADIUS.md)
        painter.setPen(QPen(QColor(p.border), 1))
        painter.setBrush(QColor(p.elevated if manager().mode is ThemeMode.DARK else "#FFFFFF"))
        painter.drawRoundedRect(pill, RADIUS.md - 1, RADIUS.md - 1)
        painter.setFont(self._font)
        for i, (text, icon_name) in enumerate(zip(self._options, self._icons, strict=True)):
            rect = QRectF(3 + i * width, 3, width, self.height() - 6)
            selected = i == self._index
            color = p.text if selected else (p.text if i == self._hover else p.text_secondary)
            metrics = QFontMetricsF(self._font)
            content = metrics.horizontalAdvance(text) + (16 + SPACE.xs + 2 if icon_name else 0)
            x = rect.left() + (rect.width() - content) / 2
            if icon_name:
                icon_color = p.accent if selected else color
                paint_icon(painter, icon_name, icon_color, QRectF(x, rect.center().y() - 8, 16, 16))
                x += 16 + SPACE.xs + 2
            painter.setPen(QColor(color))
            painter.drawText(
                QRectF(x, rect.top(), rect.right() - x, rect.height()),
                Qt.AlignmentFlag.AlignVCenter,
                text,
            )


class _Slider(QSlider):
    """A slider without the platform's square focus frame; focus rings the handle."""

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QStylePainter(self)
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        option.subControls = QStyle.SubControl.SC_SliderGroove | QStyle.SubControl.SC_SliderHandle
        focused = bool(option.state & QStyle.StateFlag.State_HasFocus)
        option.state &= ~QStyle.StateFlag.State_HasFocus
        painter.drawComplexControl(QStyle.ComplexControl.CC_Slider, option)
        if focused:
            handle = self.style().subControlRect(
                QStyle.ComplexControl.CC_Slider, option, QStyle.SubControl.SC_SliderHandle, self
            )
            ring = QColor(current().accent)
            ring.setAlphaF(0.5)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(ring, 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            side = min(handle.width(), handle.height()) + 4
            centre = QRectF(handle).center()
            painter.drawEllipse(centre, side / 2, side / 2)


class LabeledSlider(QWidget):
    """A slider with its current value printed beside it ("80 %")."""

    valueChanged = Signal(int)  # noqa: N815 - mirrors QSlider

    def __init__(
        self,
        minimum: int,
        maximum: int,
        value: int,
        *,
        format_value: Callable[[int], str] = lambda v: f"{v}",
        accessible_name: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._format = format_value
        self.slider = _Slider(Qt.Orientation.Horizontal)
        self.slider.setRange(minimum, maximum)
        self.slider.setValue(value)
        self.slider.setMinimumWidth(160)
        self.slider.setAccessibleName(accessible_name)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        self._readout = QLabel(self._format(value))
        self._readout.setFont(ui_font(TYPE.small, QFont.Weight.Medium, tabular=True))
        self._readout.setProperty("tone", "secondary")
        self._readout.setMinimumWidth(44)
        self._readout.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACE.md)
        layout.addWidget(self.slider, 1)
        layout.addWidget(self._readout)
        self.slider.valueChanged.connect(self._on_value)

    def value(self) -> int:
        return self.slider.value()

    def setValue(self, value: int) -> None:  # noqa: N802 - mirrors QSlider
        self.slider.setValue(value)

    def readout(self) -> str:
        return self._readout.text()

    def _on_value(self, value: int) -> None:
        self._readout.setText(self._format(value))
        self.valueChanged.emit(value)
