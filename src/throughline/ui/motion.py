"""Small, purposeful motion. Everything here is skipped when reduced motion is on.

Durations come from ``tokens.MOTION`` (120–240 ms). Nothing animates on the speech
path's critical line: text is always set immediately and only its opacity eases in,
so an overlay update is readable in the same frame it arrives.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QObject,
    QPropertyAnimation,
    QVariantAnimation,
    Signal,
)
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

from throughline.ui.tokens import MOTION, Easing

if TYPE_CHECKING:
    from collections.abc import Callable

_reduced = False


def set_reduced_motion(reduced: bool) -> None:
    global _reduced  # noqa: PLW0603 - one OS preference per process
    _reduced = reduced


def reduced_motion() -> bool:
    return _reduced


def curve(easing: Easing) -> QEasingCurve:
    return QEasingCurve(getattr(QEasingCurve.Type, easing.value))


class Tween(QObject):
    """A 0..1 value that eases toward a target; painted widgets read ``value``."""

    changed = Signal(float)

    def __init__(
        self,
        parent: QObject,
        duration: int = MOTION.fast,
        easing: Easing = Easing.STANDARD,
        value: float = 0.0,
    ) -> None:
        super().__init__(parent)
        self._value = value
        self._target = value
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(duration)
        self._animation.setEasingCurve(curve(easing))
        self._animation.valueChanged.connect(self._on_value)

    @property
    def value(self) -> float:
        return self._value

    @property
    def target(self) -> float:
        return self._target

    def to(self, target: float) -> None:
        if target == self._target and (
            self._animation.state() == QAbstractAnimation.State.Running or self._value == target
        ):
            return
        self._target = target
        self._animation.stop()
        if _reduced:
            self._on_value(target)
            return
        self._animation.setStartValue(self._value)
        self._animation.setEndValue(float(target))
        self._animation.start()

    def jump(self, value: float) -> None:
        self._animation.stop()
        self._target = value
        self._on_value(value)

    def _on_value(self, value: object) -> None:
        self._value = float(value)  # type: ignore[arg-type]
        self.changed.emit(self._value)


def fade_in(
    widget: QWidget,
    duration: int = MOTION.normal,
    *,
    start: float = 0.0,
    on_done: Callable[[], None] | None = None,
) -> None:
    """Ease a widget's opacity in, then remove the effect (effects cost repaint time)."""
    if _reduced or not widget.isVisible():
        if on_done:
            on_done()
        return
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(start)
    widget.setGraphicsEffect(effect)
    animation = QPropertyAnimation(effect, b"opacity", widget)
    animation.setDuration(duration)
    animation.setStartValue(start)
    animation.setEndValue(1.0)
    animation.setEasingCurve(curve(Easing.STANDARD))

    def finish() -> None:
        if widget.graphicsEffect() is effect:
            widget.setGraphicsEffect(None)  # type: ignore[arg-type]
        if on_done:
            on_done()

    animation.finished.connect(finish)
    animation.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)


def animate_property(
    target: QObject,
    name: bytes,
    end: object,
    duration: int = MOTION.normal,
    easing: Easing = Easing.STANDARD,
    *,
    start: object | None = None,
) -> QPropertyAnimation | None:
    """Animate a Qt property, or set it straight away under reduced motion."""
    if _reduced:
        target.setProperty(name.decode(), end)
        return None
    animation = QPropertyAnimation(target, name, target)
    animation.setDuration(duration)
    if start is not None:
        animation.setStartValue(start)
    animation.setEndValue(end)
    animation.setEasingCurve(curve(easing))
    animation.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
    return animation
