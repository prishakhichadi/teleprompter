"""Settings: speech, tracking, overlay, hotkeys and privacy, with plain explanations."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QSlider,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from throughline.audio.capture import list_input_devices
from throughline.errors import AudioDeviceError, ProviderError
from throughline.models.registry import SPEECH_MODELS
from throughline.settings.model import Sensitivity, Settings, SummaryProvider
from throughline.ui.components import label

if TYPE_CHECKING:
    from collections.abc import Mapping

    from throughline.settings.model import HotkeySettings

_LANGUAGES = {
    "en": "English",
    "auto": "Detect automatically",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "hi": "Hindi",
    "pt": "Portuguese",
    "zh": "Chinese",
    "ja": "Japanese",
}
_SENSITIVITY_TEXT = {
    Sensitivity.RELAXED: "Relaxed: follows loose paraphrases",
    Sensitivity.BALANCED: "Balanced (recommended)",
    Sensitivity.STRICT: "Strict: only close matches",
}
_PROVIDER_TEXT = {
    SummaryProvider.LOCAL: "On this computer (instant, private)",
    SummaryProvider.OLLAMA: "Ollama on this computer",
    SummaryProvider.OPENAI: "OpenAI (cloud, your key)",
    SummaryProvider.ANTHROPIC: "Anthropic (cloud, your key)",
}


def _form(tab: QTabWidget, title: str) -> QFormLayout:
    widget = QWidget()
    form = QFormLayout(widget)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
    tab.addTab(widget, title)
    return form


def _combo(items: Mapping[Any, str], current: object) -> QComboBox:
    combo = QComboBox()
    for value, text in items.items():
        combo.addItem(text, value)
    index = combo.findData(current)
    combo.setCurrentIndex(max(index, 0))
    return combo


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumWidth(560)
        self._settings = settings
        tabs = QTabWidget()
        self._build_speech(_form(tabs, "Speech"))
        self._build_tracking(_form(tabs, "Tracking"))
        self._build_overlay(_form(tabs, "Overlay"))
        self._build_hotkeys(_form(tabs, "Hotkeys"), settings.hotkeys)
        self._build_privacy(_form(tabs, "Privacy"))
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(buttons)
        self._result = settings

    # ------------------------------------------------------------------ tabs

    def _build_speech(self, form: QFormLayout) -> None:
        speech = self._settings.speech
        self._model = _combo(
            {
                key: f"{spec.label} · ~{spec.approx_download_mb} MB"
                for key, spec in SPEECH_MODELS.items()
            },
            speech.model,
        )
        self._model_hint = label("", "caption", wrap=True)
        self._model.currentIndexChanged.connect(self._update_model_hint)
        self._update_model_hint()
        self._language = _combo(_LANGUAGES, speech.language)
        self._microphone = QComboBox()
        self._microphone.addItem("System default", None)
        try:
            for device in list_input_devices():
                self._microphone.addItem(device.name, device.name)
        except AudioDeviceError as exc:
            self._microphone.setToolTip(exc.user_text())
        self._microphone.setCurrentIndex(max(self._microphone.findData(speech.microphone), 0))
        form.addRow("Speech model", self._model)
        form.addRow("", self._model_hint)
        form.addRow("Presentation language", self._language)
        form.addRow("Microphone", self._microphone)

    def _update_model_hint(self) -> None:
        spec = SPEECH_MODELS[str(self._model.currentData())]
        self._model_hint.setText(spec.description)

    def _build_tracking(self, form: QFormLayout) -> None:
        tracking = self._settings.tracking
        self._sensitivity = _combo(_SENSITIVITY_TEXT, tracking.sensitivity)
        self._auto_advance = QCheckBox(
            "Advance my slide count when I start the next slide's content"
        )
        self._auto_advance.setChecked(tracking.auto_advance)
        self._ghost = QCheckBox("Ghost presenter: show a recovery summary when I skip a section")
        self._ghost.setChecked(tracking.ghost_mode)
        form.addRow("Sensitivity", self._sensitivity)
        form.addRow(self._auto_advance)
        form.addRow(self._ghost)
        form.addRow(
            label(
                "Auto-advance only changes what Throughline follows; it never presses keys in "
                "your presentation app.",
                "caption",
                wrap=True,
            )
        )

    def _build_overlay(self, form: QFormLayout) -> None:
        overlay = self._settings.overlay
        self._opacity = QSlider(Qt.Orientation.Horizontal)
        self._opacity.setRange(30, 100)
        self._opacity.setValue(round(overlay.opacity * 100))
        self._opacity.setAccessibleName("Overlay opacity")
        self._text_scale = QSlider(Qt.Orientation.Horizontal)
        self._text_scale.setRange(75, 200)
        self._text_scale.setValue(round(overlay.text_scale * 100))
        self._text_scale.setAccessibleName("Overlay text size")
        self._compact = QCheckBox("Compact: current point only")
        self._compact.setChecked(overlay.compact)
        self._click_through = QCheckBox("Click-through: clicks go to the window underneath")
        self._click_through.setChecked(overlay.click_through)
        form.addRow("Opacity", self._opacity)
        form.addRow("Text size", self._text_scale)
        form.addRow(self._compact)
        form.addRow(self._click_through)
        form.addRow(
            label(
                "Drag the overlay to move it; it snaps to screen edges and remembers its place. "
                "Double-click toggles compact view. In click-through mode, use the show/hide "
                "hotkey to reach it.",
                "caption",
                wrap=True,
            )
        )

    def _build_hotkeys(self, form: QFormLayout, hotkeys: HotkeySettings) -> None:
        self._hotkey_fields: dict[str, QLineEdit] = {}
        names = {
            "toggle_overlay": "Show/hide overlay",
            "next_slide": "Next slide",
            "previous_slide": "Previous slide",
            "pause_listening": "Pause listening",
            "skip_point": "Skip a point on purpose",
        }
        for field, text in names.items():
            edit = QLineEdit(str(getattr(hotkeys, field)))
            edit.setAccessibleName(text)
            self._hotkey_fields[field] = edit
            form.addRow(text, edit)
        self._follow_keys = QCheckBox("Follow arrow/space keys pressed in PowerPoint or Keynote")
        self._follow_keys.setChecked(hotkeys.follow_presentation_keys)
        form.addRow(self._follow_keys)
        form.addRow(
            label(
                "Format: <ctrl>+<alt>+o. On macOS, hotkeys and key following need Accessibility "
                "permission (System Settings → Privacy & Security → Accessibility).",
                "caption",
                wrap=True,
            )
        )

    def _build_privacy(self, form: QFormLayout) -> None:
        privacy = self._settings.privacy
        self._provider = _combo(_PROVIDER_TEXT, privacy.summary_provider)
        self._provider_note = label("", "caption", wrap=True)
        self._api_key = QLineEdit()
        self._api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key.setPlaceholderText("Paste your own API key (stored in your OS keychain)")
        self._provider.currentIndexChanged.connect(self._update_provider_note)
        self._update_provider_note()
        self._history = QCheckBox("Keep a history of my sessions on this computer")
        self._history.setChecked(privacy.keep_history)
        self._analytics = QCheckBox("Share anonymous usage statistics (off by default)")
        self._analytics.setChecked(privacy.usage_analytics)
        self._crashes = QCheckBox("Offer to send crash reports (you review each one first)")
        self._crashes.setChecked(privacy.crash_reports)
        self._updates = QCheckBox("Check GitHub for new versions (sends no personal data)")
        self._updates.setChecked(self._settings.check_for_updates)
        form.addRow("Recovery summaries", self._provider)
        form.addRow("", self._provider_note)
        form.addRow("API key", self._api_key)
        form.addRow(self._history)
        form.addRow(self._analytics)
        form.addRow(self._crashes)
        form.addRow(self._updates)
        form.addRow(
            label(
                "Your audio and transcripts never leave this computer. Usage statistics contain "
                "no text, audio or file names; see PRIVACY.md.",
                "caption",
                wrap=True,
            )
        )

    def _update_provider_note(self) -> None:
        provider = SummaryProvider(self._provider.currentData())
        if provider.is_cloud:
            text = (
                "When you skip a section, the skipped points' text is sent to this provider to "
                "write a recovery summary. Nothing else leaves your device."
            )
        elif provider is SummaryProvider.OLLAMA:
            text = "Requires Ollama running locally. Text stays on this computer."
        else:
            text = "Summaries are built instantly from your own notes. Nothing leaves your device."
        self._provider_note.setText(text)
        self._api_key.setEnabled(provider.is_cloud)

    # ------------------------------------------------------------------ save

    def _save(self) -> None:
        provider = SummaryProvider(self._provider.currentData())
        key = self._api_key.text().strip()
        if provider.is_cloud and key:
            from throughline.summary.providers import store_api_key

            try:
                store_api_key(provider, key)
            except ProviderError as exc:
                QMessageBox.warning(self, "Couldn't save the key", exc.user_text())
                return
        current = self._settings
        update = {
            "check_for_updates": self._updates.isChecked(),
            "speech": current.speech.model_copy(
                update={
                    "model": self._model.currentData(),
                    "language": self._language.currentData(),
                    "microphone": self._microphone.currentData(),
                }
            ),
            "tracking": current.tracking.model_copy(
                update={
                    "sensitivity": self._sensitivity.currentData(),
                    "auto_advance": self._auto_advance.isChecked(),
                    "ghost_mode": self._ghost.isChecked(),
                }
            ),
            "overlay": current.overlay.model_copy(
                update={
                    "opacity": self._opacity.value() / 100,
                    "text_scale": self._text_scale.value() / 100,
                    "compact": self._compact.isChecked(),
                    "click_through": self._click_through.isChecked(),
                }
            ),
            "hotkeys": current.hotkeys.model_copy(
                update={
                    **{name: edit.text().strip() for name, edit in self._hotkey_fields.items()},
                    "follow_presentation_keys": self._follow_keys.isChecked(),
                }
            ),
            "privacy": current.privacy.model_copy(
                update={
                    "summary_provider": provider,
                    "keep_history": self._history.isChecked(),
                    "usage_analytics": self._analytics.isChecked(),
                    "crash_reports": self._crashes.isChecked(),
                }
            ),
        }
        language = str(self._language.currentData())
        if language != "en" and str(self._model.currentData()).endswith(".en"):
            QMessageBox.information(
                self,
                "Multilingual model needed",
                "English-only speech models can't transcribe other languages. Choose "
                "“Multilingual” as the speech model.",
            )
            return
        self._result = Settings.model_validate(current.model_copy(update=update).model_dump())
        self.accept()

    def result_settings(self) -> Settings:
        return self._result
