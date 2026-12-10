"""First-run setup in under two minutes: mic, models, calibration, first deck."""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING, Final

import numpy as np
from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QProgressBar,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from throughline.audio.capture import MicrophoneSource, list_input_devices
from throughline.branding import APP_NAME
from throughline.errors import AudioDeviceError, ThroughlineError
from throughline.services.calibration import (
    CALIBRATION_SECONDS,
    PASSAGE,
    CalibrationResult,
    calibrate,
    passage_deck,
)
from throughline.services.factory import PipelineBuilder, required_models
from throughline.stt.endpointing import SAMPLE_RATE
from throughline.ui.components import LevelMeter, button, hstack, label
from throughline.ui.session import microphone_index
from throughline.ui.tokens import SPACE

if TYPE_CHECKING:
    import numpy.typing as npt
    from PySide6.QtGui import QCloseEvent

    from throughline.paths import AppPaths
    from throughline.settings.model import Settings

logger = logging.getLogger(__name__)

POLL_MS: Final = 50
QUIET_LEVEL: Final = 0.12


class Onboarding(QDialog):
    """Returns updated settings via ``result_settings()``; ``wants_sample`` says
    whether the user chose to try the sample deck at the end."""

    _download_progress = Signal(str, float, str)
    _download_done = Signal(str)
    _calibration_done = Signal(object)

    def __init__(self, settings: Settings, paths: AppPaths, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Welcome to {APP_NAME}")
        self.setMinimumSize(620, 440)
        self._settings = settings
        self._paths = paths
        self._source: MicrophoneSource | None = None
        self._recording: list[npt.NDArray[np.float32]] | None = None
        self._recorded_samples = 0
        self.wants_sample = False
        self._timer = QTimer(self)
        self._timer.setInterval(POLL_MS)
        self._timer.timeout.connect(self._poll_microphone)
        self._pages = QStackedWidget()
        for build in (
            self._build_welcome,
            self._build_microphone,
            self._build_models,
            self._build_calibration,
            self._build_done,
        ):
            self._pages.addWidget(build())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACE.xxl, SPACE.xl, SPACE.xxl, SPACE.xl)
        layout.addWidget(self._pages)
        self._download_progress.connect(self._on_download_progress)
        self._download_done.connect(self._on_download_done)
        self._calibration_done.connect(self._on_calibration_done)

    # ------------------------------------------------------------------ pages

    @staticmethod
    def _page(*widgets: QWidget) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(SPACE.lg)
        for widget in widgets:
            layout.addWidget(widget)
        layout.addStretch(1)
        return page

    def _go(self, index: int) -> None:
        self._pages.setCurrentIndex(index)
        if index != 1:
            # Leaving the mic check, or skipping calibration: release the microphone.
            self._recording = None
            self._close_microphone()
        if index == 1:
            self._open_microphone()
        elif index == 2:
            self._refresh_models()

    def _build_welcome(self) -> QWidget:
        return self._page(
            label(f"Welcome to {APP_NAME}", "display"),
            label(
                "Throughline listens while you present and keeps your place in your script: "
                "what you're on, what's next, and anything you skipped. It follows "
                "paraphrasing, so you don't have to read word for word.",
                "body",
                wrap=True,
            ),
            label(
                "Private by design: your voice is transcribed on this computer and never "
                "uploaded. Setup takes about two minutes.",
                "muted",
                wrap=True,
            ),
            hstack(None, button("Get started", lambda: self._go(1), variant="primary")),
        )

    def _build_microphone(self) -> QWidget:
        self._device = QComboBox()
        self._device.addItem("System default", None)
        try:
            for device in list_input_devices():
                self._device.addItem(device.name, device.name)
        except AudioDeviceError as exc:
            logger.info("No input devices: %s", exc)
        self._device.setCurrentIndex(
            max(self._device.findData(self._settings.speech.microphone), 0)
        )
        self._device.currentIndexChanged.connect(self._open_microphone)
        self._meter = LevelMeter()
        self._mic_status = label("Say something: the bar should move.", "muted", wrap=True)
        self._mic_next = button("Sounds good", lambda: self._go(2), variant="primary")
        return self._page(
            label("Check your microphone", "title"),
            label(
                "Your computer may ask for permission to use the microphone. Choose Allow, "
                "Throughline needs it to follow along.",
                "body",
                wrap=True,
            ),
            hstack(label("Microphone"), self._device, stretch_last=True),
            self._meter,
            self._mic_status,
            hstack(button("Back", lambda: self._go(0)), None, self._mic_next),
        )

    def _build_models(self) -> QWidget:
        specs = required_models(self._settings)
        total = sum(spec.approx_download_mb for spec in specs)
        names = " and ".join(spec.label.lower() for spec in specs)
        self._models_text = label(
            f"Throughline needs a {names} model (about {total} MB in total). They download "
            "once and then everything works offline.",
            "body",
            wrap=True,
        )
        self._models_bar = QProgressBar()
        self._models_bar.setRange(0, 100)
        self._models_bar.setAccessibleName("Download progress")
        self._models_status = label("", "caption", wrap=True)
        self._models_button = button("Download", self._start_download, variant="primary")
        self._models_next = button("Continue", lambda: self._go(3), variant="primary")
        return self._page(
            label("Download the speech models", "title"),
            self._models_text,
            self._models_bar,
            self._models_status,
            hstack(
                button("Back", lambda: self._go(1)), None, self._models_button, self._models_next
            ),
        )

    def _build_calibration(self) -> QWidget:
        passage = "\n".join(PASSAGE)
        self._calibration_text = label(passage, "subtitle", wrap=True)
        self._calibration_meter = LevelMeter()
        self._calibration_status = label(
            f"Press Start and read the lines above at your normal pace. It takes about "
            f"{CALIBRATION_SECONDS:.0f} seconds.",
            "muted",
            wrap=True,
        )
        self._calibration_bar = QProgressBar()
        self._calibration_bar.setRange(0, round(CALIBRATION_SECONDS * 10))
        self._calibration_button = button("Start", self._start_recording, variant="primary")
        skip = button("Skip", lambda: self._go(4), variant="link")
        self._calibration_next = button("Continue", lambda: self._go(4), variant="primary")
        self._calibration_next.setVisible(False)
        return self._page(
            label("Tune to your voice", "title"),
            self._calibration_text,
            self._calibration_meter,
            self._calibration_bar,
            self._calibration_status,
            hstack(skip, None, self._calibration_button, self._calibration_next),
        )

    def _build_done(self) -> QWidget:
        return self._page(
            label("You're ready", "display"),
            label(
                "Open a PowerPoint, PDF, Word document or text script, or rehearse the sample "
                "deck to see how it works. Tip: in Rehearsal mode you'll get a report afterwards.",
                "body",
                wrap=True,
            ),
            hstack(
                None,
                button("Open my own deck", self._finish),
                button("Try the sample deck", self._finish_with_sample, variant="primary"),
            ),
        )

    # ------------------------------------------------------------------ microphone

    def _open_microphone(self) -> None:
        self._close_microphone()
        name = self._device.currentData()
        self._settings = self._settings.model_copy(
            update={"speech": self._settings.speech.model_copy(update={"microphone": name})}
        )
        try:
            self._source = MicrophoneSource(microphone_index(name))
            self._source.start()
        except AudioDeviceError as exc:
            self._source = None
            self._mic_status.setText(exc.user_text())
            return
        self._mic_status.setText("Say something: the bar should move.")
        self._timer.start()

    def _close_microphone(self) -> None:
        self._timer.stop()
        if self._source is not None:
            self._source.stop()
            self._source = None

    def _poll_microphone(self) -> None:
        if self._source is None:
            return
        frames: list[npt.NDArray[np.float32]] = []
        while (frame := self._source.read_frame(0.0)) is not None:
            frames.append(frame)
        if not frames:
            return
        block = np.concatenate(frames)
        rms = float(np.sqrt(np.mean(np.square(block))))
        self._meter.set_rms(rms)
        self._calibration_meter.set_rms(rms)
        if self._pages.currentIndex() == 1 and self._meter.level > QUIET_LEVEL:
            self._mic_status.setText("We can hear you.")
        if self._recording is not None:
            self._recording.append(block)
            self._recorded_samples += len(block)
            self._calibration_bar.setValue(round(self._recorded_samples / SAMPLE_RATE * 10))
            if self._recorded_samples >= CALIBRATION_SECONDS * SAMPLE_RATE:
                self._stop_recording()

    # ------------------------------------------------------------------ models

    def _refresh_models(self) -> None:
        self._close_microphone()
        missing = PipelineBuilder(self._settings, self._paths).missing_models()
        ready = not missing
        self._models_button.setVisible(not ready)
        self._models_next.setVisible(ready)
        self._models_bar.setValue(100 if ready else 0)
        self._models_status.setText("Models are already downloaded." if ready else "")

    def _start_download(self) -> None:
        self._models_button.setEnabled(False)
        self._models_status.setText("Starting download…")
        builder = PipelineBuilder(self._settings, self._paths)

        def work() -> None:
            try:
                for spec in builder.missing_models():
                    label_text = spec.label

                    def progress(fraction: float, detail: str, name: str = label_text) -> None:
                        self._download_progress.emit(name, fraction, detail)

                    builder.store.ensure(spec, progress)
            except ThroughlineError as exc:
                self._download_done.emit(exc.user_text())
                return
            self._download_done.emit("")

        threading.Thread(target=work, name="download-models", daemon=True).start()

    def _on_download_progress(self, model: str, fraction: float, detail: str) -> None:
        if fraction >= 0:
            self._models_bar.setValue(round(fraction * 100))
        self._models_status.setText(f"{model}: {detail}")

    def _on_download_done(self, error: str) -> None:
        self._models_button.setEnabled(True)
        if error:
            self._models_status.setText(error)
            self._models_button.setText("Try again")
            return
        self._models_bar.setValue(100)
        self._models_status.setText("Downloaded. Throughline now works offline.")
        self._models_button.setVisible(False)
        self._models_next.setVisible(True)

    # ------------------------------------------------------------------ calibration

    def _start_recording(self) -> None:
        self._open_microphone()
        if self._source is None:
            self._calibration_status.setText(
                "The microphone isn't available. You can skip this step."
            )
            return
        self._recording = []
        self._recorded_samples = 0
        self._calibration_button.setEnabled(False)
        self._calibration_status.setText("Listening… read the lines above.")

    def _stop_recording(self) -> None:
        recording = self._recording or []
        self._recording = None
        self._close_microphone()
        self._calibration_status.setText("Analysing…")
        audio = np.concatenate(recording) if recording else np.zeros(0, dtype=np.float32)
        builder = PipelineBuilder(self._settings, self._paths)

        def work() -> None:
            try:
                deck = passage_deck()
                pipeline = builder.build(deck)
                text = pipeline.recognizer.transcribe(audio).text
                best = [0.0] * len(deck.points)
                for fragment in pipeline.matcher.score_transcript(text):
                    for i, score in enumerate(fragment.scores):
                        best[i] = max(best[i], float(score))
                self._calibration_done.emit(calibrate(audio, best))
            except ThroughlineError as exc:
                self._calibration_done.emit(exc.user_text())
            except Exception:
                logger.exception("Calibration failed")
                self._calibration_done.emit("Calibration didn't work this time. You can skip it.")

        threading.Thread(target=work, name="calibrate", daemon=True).start()

    def _on_calibration_done(self, result: CalibrationResult | str) -> None:
        self._calibration_button.setEnabled(True)
        self._calibration_button.setText("Try again")
        if isinstance(result, str):
            self._calibration_status.setText(result)
            return
        self._calibration_status.setText(result.advice())
        if result.sentences_heard:
            tracking = self._settings.tracking.model_copy(
                update={"calibration_offset": result.offset}
            )
            self._settings = self._settings.model_copy(update={"tracking": tracking})
            self._calibration_next.setVisible(True)

    # ------------------------------------------------------------------ finish

    def _finish(self) -> None:
        self._settings = self._settings.model_copy(update={"onboarding_complete": True})
        self.accept()

    def _finish_with_sample(self) -> None:
        self.wants_sample = True
        self._finish()

    def result_settings(self) -> Settings:
        return self._settings

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        self._close_microphone()
        super().closeEvent(event)

    def done(self, result: int) -> None:
        self._close_microphone()
        super().done(result)
