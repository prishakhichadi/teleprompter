"""Settings: grouped, searchable, with a plain sentence under every option.

Sections live on one scrolling page so search can show matches from all of them
at once; the left column jumps between sections. Overlay changes show up
instantly in a preview at the top of that section.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from throughline.audio.capture import list_input_devices
from throughline.errors import AudioDeviceError, ProviderError
from throughline.models.registry import SPEECH_MODELS
from throughline.settings.model import Sensitivity, Settings, SummaryProvider
from throughline.ui.assets import display_font, ui_font
from throughline.ui.components import label
from throughline.ui.kit.buttons import Button
from throughline.ui.kit.controls import LabeledSlider, Toggle
from throughline.ui.kit.feedback import Dialog
from throughline.ui.kit.inputs import SearchField, Select, ShortcutEdit
from throughline.ui.kit.surfaces import Card, EmptyState, divider
from throughline.ui.overlay import card_alpha
from throughline.ui.shell import NavItem
from throughline.ui.theme import current, manager
from throughline.ui.thumbs import paint_slide
from throughline.ui.tokens import OVERLAY, RADIUS, SPACE, TYPE, ThemeMode

if TYPE_CHECKING:
    from PySide6.QtGui import QPaintEvent

    from throughline.settings.model import HotkeySettings

_LANGUAGES: Final = {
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
_SENSITIVITY_TEXT: Final = {
    Sensitivity.RELAXED: "Relaxed",
    Sensitivity.BALANCED: "Balanced",
    Sensitivity.STRICT: "Strict",
}
_PROVIDER_TEXT: Final = {
    SummaryProvider.LOCAL: "On this computer",
    SummaryProvider.OLLAMA: "Ollama on this computer",
    SummaryProvider.OPENAI: "OpenAI, with your key",
    SummaryProvider.ANTHROPIC: "Anthropic, with your key",
}
_HOTKEYS: Final = {
    "next_slide": ("Next slide", "Move Throughline to the next slide."),
    "previous_slide": ("Previous slide", "Go back one slide."),
    "pause_listening": ("Pause or resume", "Stop listening for a moment, then pick up again."),
    "toggle_overlay": (
        "Show or hide the overlay",
        "Also the way to reach it in click-through mode.",
    ),
    "skip_point": ("Skip a point on purpose", "Tell Throughline you left it out deliberately."),
}


CONTROL_WIDTH: Final = 280


class SettingRow(QWidget):
    """A setting's name and one-sentence description, with its control on the right.

    ``wide`` puts the control under the text, for sliders and long inputs.
    """

    def __init__(
        self, title: str, description: str, control: QWidget, *, wide: bool = False
    ) -> None:
        super().__init__()
        self.title_text = title
        self.description_text = description
        layout = QVBoxLayout(self) if wide else QHBoxLayout(self)
        layout.setContentsMargins(0, SPACE.md, 0, SPACE.md)
        layout.setSpacing(SPACE.sm if wide else SPACE.xl)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.title = label(title, "strong")
        text.addWidget(self.title)
        self.description = label(description, "caption", wrap=True)
        self.description.setVisible(bool(description))
        text.addWidget(self.description)
        layout.addLayout(text, 1)
        if wide:
            layout.addWidget(control)
        else:
            if isinstance(control, QComboBox | QLineEdit):
                control.setFixedWidth(CONTROL_WIDTH)  # one column edge for every picker
            layout.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        self.control = control
        control.setAccessibleName(control.accessibleName() or title)
        control.setAccessibleDescription(description)

    def matches(self, query: str) -> bool:
        query = query.casefold().strip()
        return not query or query in f"{self.title_text} {self.description_text}".casefold()


class SettingsSection(QWidget):
    """A heading over a card of setting rows separated by hairlines."""

    def __init__(self, key: str, title: str, subtitle: str) -> None:
        super().__init__()
        self.key = key
        self.title_text = title
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACE.lg)
        heading = label(title, "title")
        heading.setFont(display_font(TYPE.title + 4))
        note = label(subtitle, "secondary", wrap=True)
        head = QVBoxLayout()
        head.setSpacing(SPACE.xs)  # the subtitle belongs to its heading, not to the card
        head.addWidget(heading)
        head.addWidget(note)
        layout.addLayout(head)
        self.extra = QVBoxLayout()
        self.extra.setSpacing(SPACE.md)
        layout.addLayout(self.extra)
        self.card = Card(padding=SPACE.xl, spacing=0)
        self.card.body.setContentsMargins(SPACE.xl, SPACE.xs, SPACE.xl, SPACE.xs)
        layout.addWidget(self.card)
        self.rows: list[SettingRow] = []
        self._dividers: list[QFrame] = []

    def add(self, row: SettingRow) -> SettingRow:
        if self.rows:
            rule = divider()
            self._dividers.append(rule)
            self.card.body.addWidget(rule)
        self.rows.append(row)
        self.card.body.addWidget(row)
        return row

    def filter(self, query: str) -> int:
        """Show only matching rows; returns how many are visible."""
        visible = 0
        for i, row in enumerate(self.rows):
            show = row.matches(query) or query.casefold() in self.title_text.casefold()
            row.setVisible(show)
            if i > 0:
                self._dividers[i - 1].setVisible(show and visible > 0)
            visible += int(show)
        self.setVisible(visible > 0)
        return visible


class OverlayPreview(QWidget):
    """A miniature of the overlay over a slide, redrawn as overlay settings change."""

    def __init__(self) -> None:
        super().__init__()
        self.opacity = 0.94
        self.text_scale = 1.0
        self.compact = False
        self.setMinimumHeight(220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("Overlay preview")
        manager().changed.connect(self.update)

    def set_values(self, *, opacity: float, text_scale: float, compact: bool) -> None:
        self.opacity, self.text_scale, self.compact = opacity, text_scale, compact
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(560, 220)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        p = current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        stage = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        paint_slide(
            painter,
            stage,
            title="The urban heat island",
            lines=4,
            tint="#7FA7E0",
            p=p,
            dark=manager().mode is ThemeMode.DARK,
            title_px=22,
        )
        scale = 0.62 * self.text_scale
        width = min(stage.width() - 48, 420.0)
        current_font = ui_font(round(OVERLAY_CURRENT_PX * scale), QFont.Weight.DemiBold)
        next_font = ui_font(max(9, round(OVERLAY_NEXT_PX * scale)))
        current_text = "Cities run up to seven degrees hotter than the countryside"
        cm = QFontMetricsF(current_font)
        text_w = width - 40
        current_h = cm.boundingRect(
            QRectF(0, 0, text_w, 400), Qt.TextFlag.TextWordWrap, current_text
        ).height()
        height = 16 + 14 + 8 + current_h + 16 + (0 if self.compact else 30)
        card = QRectF(stage.right() - width - 20, stage.bottom() - height - 18, width, height)
        x, y = self._paint_chrome(painter, card)
        y += 14 + 8
        painter.setFont(current_font)
        painter.setPen(QColor(OVERLAY.text))
        painter.drawText(
            QRectF(x, y, text_w, current_h + 4), Qt.TextFlag.TextWordWrap, current_text
        )
        y += current_h + 8
        if not self.compact:
            painter.setFont(next_font)
            painter.setPen(QColor(OVERLAY.text_secondary))
            painter.drawText(
                QRectF(x, y, text_w, 24),
                Qt.AlignmentFlag.AlignLeft,
                "Next: Dark surfaces soak up sunlight all day",
            )

    def _paint_chrome(self, painter: QPainter, card: QRectF) -> tuple[float, float]:
        """Shadow, translucent card, listening dot, slide label and progress segments."""
        shadow = QColor(0, 0, 0, 60)
        painter.setPen(Qt.PenStyle.NoPen)
        for spread in (6, 3):
            shadow.setAlpha(18 if spread == 6 else 30)
            painter.setBrush(shadow)
            painter.drawRoundedRect(
                card.adjusted(-spread / 2, 0, spread / 2, spread), RADIUS.xl, RADIUS.xl
            )
        fill = QColor(OVERLAY.card)
        fill.setAlphaF(card_alpha(self.opacity))
        painter.setBrush(fill)
        painter.setPen(QPen(QColor(255, 255, 255, 22), 1))
        painter.drawRoundedRect(card, RADIUS.xl, RADIUS.xl)
        x = card.left() + 20
        y = card.top() + 16
        painter.setPen(Qt.PenStyle.NoPen)
        glow = QColor(OVERLAY.accent)
        glow.setAlphaF(0.25)
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(x + 4, y + 6), 6, 6)
        painter.setBrush(QColor(OVERLAY.accent))
        painter.drawEllipse(QPointF(x + 4, y + 6), 3, 3)
        painter.setFont(ui_font(11, QFont.Weight.Medium))
        painter.setPen(QColor(OVERLAY.text_muted))
        painter.drawText(QPointF(x + 16, y + 10), "Slide 2 of 5")
        segments = 5
        seg_w = 14.0
        for i in range(segments):
            color = QColor(OVERLAY.accent if i < 2 else OVERLAY.track)
            painter.setBrush(color)
            painter.setPen(Qt.PenStyle.NoPen)
            sx = card.right() - 20 - (segments - i) * (seg_w + 4) + 4
            painter.drawRoundedRect(QRectF(sx, y + 4, seg_w, 3), 1.5, 1.5)
        return x, y


OVERLAY_CURRENT_PX: Final = TYPE.overlay_current
OVERLAY_NEXT_PX: Final = TYPE.overlay_next


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.resize(940, 680)
        self.setMinimumSize(760, 520)
        self._settings = settings
        self._result = settings

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        nav, nav_layout_items = self._build_nav()
        nav_layout = nav_layout_items
        root.addWidget(nav)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("scroll-body")
        self._column = QVBoxLayout(content)
        self._column.setContentsMargins(SPACE.xxl, SPACE.xl, SPACE.xxl, SPACE.xxl)
        self._column.setSpacing(SPACE.xxxl)
        self._scroll.setWidget(content)
        self._scroll.verticalScrollBar().valueChanged.connect(self._sync_nav)
        right.addWidget(self._scroll, 1)

        self.sections: list[SettingsSection] = [
            self._build_speech(),
            self._build_tracking(),
            self._build_overlay(),
            self._build_hotkeys(settings.hotkeys),
            self._build_privacy(),
        ]
        icons = {
            "speech": "mic",
            "tracking": "target",
            "overlay": "monitor",
            "hotkeys": "keyboard",
            "privacy": "shield-check",
        }
        for section in self.sections:
            self._column.addWidget(section)
            item = NavItem(icons[section.key], section.title_text)
            item.clicked.connect(lambda s=section: self.scroll_to(s.key))
            self._nav[section.key] = item
            nav_layout_items.addWidget(item)
        nav_layout.addStretch(1)
        self.no_results = EmptyState(
            "search", "No settings match", "Try another word, like “opacity” or “microphone”."
        )
        self.no_results.setVisible(False)
        self._column.addWidget(self.no_results)
        self._column.addStretch(1)

        right.addWidget(divider())  # the save bar sits on its own edge, never mid-row
        right.addWidget(self._build_footer())
        root.addLayout(right, 1)
        self._nav["speech"].set_selected(True)
        self._update_preview()

    def _build_nav(self) -> tuple[QFrame, QVBoxLayout]:
        nav = QFrame()
        nav.setProperty("role", "sidebar")
        nav.setFixedWidth(220)
        nav_layout = QVBoxLayout(nav)
        nav_layout.setContentsMargins(SPACE.md, SPACE.xl, SPACE.md, SPACE.lg)
        nav_layout.setSpacing(SPACE.xxs)
        self.search = SearchField("Search settings")
        self.search.textChanged.connect(self._filter)
        nav_layout.addWidget(self.search)
        nav_layout.addSpacing(SPACE.lg)
        self._nav: dict[str, NavItem] = {}
        return nav, nav_layout

    def _build_footer(self) -> QFrame:
        bar = QFrame()
        bar.setProperty("role", "panel")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(SPACE.xxl, SPACE.md, SPACE.xxl, SPACE.md)
        bar_layout.addWidget(label("Changes apply when you save.", "caption"))
        bar_layout.addStretch(1)
        self.cancel = Button("Cancel", self.reject)
        self.save = Button("Save changes", self._save, variant="primary")
        self.save.setDefault(True)
        bar_layout.addWidget(self.cancel)
        bar_layout.addWidget(self.save)
        return bar

    # ------------------------------------------------------------------ sections

    def _build_speech(self) -> SettingsSection:
        speech = self._settings.speech
        section = SettingsSection(
            "speech", "Speech", "How Throughline hears you. Everything runs on this computer."
        )
        self._model = Select(
            {
                key: f"{spec.label} · {spec.approx_download_mb} MB"
                for key, spec in SPEECH_MODELS.items()
            },
            speech.model,
        )
        self._model_row = section.add(SettingRow("Speech model", "", self._model))
        self._model.currentIndexChanged.connect(self._update_model_hint)
        self._update_model_hint()
        self._language = Select(_LANGUAGES, speech.language)
        section.add(
            SettingRow(
                "Presentation language",
                "The language you'll speak in. Other languages need the multilingual model.",
                self._language,
            )
        )
        self._microphone = Select()
        self._microphone.addItem("System default", None)
        try:
            for device in list_input_devices():
                self._microphone.addItem(device.name, device.name)
        except AudioDeviceError as exc:
            self._microphone.setToolTip(exc.user_text())
        self._microphone.setCurrentIndex(max(self._microphone.findData(speech.microphone), 0))
        section.add(SettingRow("Microphone", "The input Throughline listens to.", self._microphone))
        return section

    def _update_model_hint(self) -> None:
        spec = SPEECH_MODELS[str(self._model.currentData())]
        self._model_row.description.setText(spec.description)
        self._model_row.description.setVisible(True)
        self._model_row.description_text = spec.description

    def _build_tracking(self) -> SettingsSection:
        tracking = self._settings.tracking
        section = SettingsSection(
            "tracking", "Tracking", "How closely Throughline matches what you say to your script."
        )
        self._sensitivity = Select(_SENSITIVITY_TEXT, tracking.sensitivity)
        section.add(
            SettingRow(
                "Sensitivity",
                "Relaxed follows loose paraphrases; Strict waits for close matches. "
                "Balanced suits most people.",
                self._sensitivity,
            )
        )
        self._auto_advance = Toggle(tracking.auto_advance)
        section.add(
            SettingRow(
                "Auto-advance",
                "Move to the next slide when you start its content. This never presses "
                "keys in your presentation app.",
                self._auto_advance,
            )
        )
        self._ghost = Toggle(tracking.ghost_mode)
        section.add(
            SettingRow(
                "Ghost presenter",
                "If you skip a whole section, show a short summary to help you recover.",
                self._ghost,
            )
        )
        return section

    def _build_overlay(self) -> SettingsSection:
        overlay = self._settings.overlay
        section = SettingsSection(
            "overlay",
            "Overlay",
            "The floating card you glance at while presenting. Changes show up here instantly.",
        )
        self.preview = OverlayPreview()
        section.extra.addWidget(self.preview)
        self._opacity = LabeledSlider(
            30,
            100,
            round(overlay.opacity * 100),
            format_value=lambda v: f"{v}%",
            accessible_name="Overlay opacity",
        )
        section.add(
            SettingRow(
                "Opacity",
                "Lower it to let more of your slides show through.",
                self._opacity,
                wide=True,
            )
        )
        self._text_scale = LabeledSlider(
            75,
            200,
            round(overlay.text_scale * 100),
            format_value=lambda v: f"{v}%",
            accessible_name="Overlay text size",
        )
        section.add(
            SettingRow(
                "Text size",
                "Make the current point easy to read from where you stand.",
                self._text_scale,
                wide=True,
            )
        )
        self._compact = Toggle(overlay.compact)
        section.add(
            SettingRow(
                "Compact",
                "Show only the current point. Double-click the overlay to switch.",
                self._compact,
            )
        )
        self._click_through = Toggle(overlay.click_through)
        section.add(
            SettingRow(
                "Click-through",
                "Clicks pass to the window underneath. Use the show or hide shortcut to reach it.",
                self._click_through,
            )
        )
        for control in (self._opacity, self._text_scale):
            control.valueChanged.connect(self._update_preview)
        self._compact.toggled.connect(self._update_preview)
        return section

    def _update_preview(self) -> None:
        self.preview.set_values(
            opacity=self._opacity.value() / 100,
            text_scale=self._text_scale.value() / 100,
            compact=self._compact.isChecked(),
        )

    def _build_hotkeys(self, hotkeys: HotkeySettings) -> SettingsSection:
        section = SettingsSection(
            "hotkeys",
            "Shortcuts",
            "These work everywhere, even while your slides have focus. Click one to record "
            "a new combination.",
        )
        self._hotkey_fields: dict[str, ShortcutEdit] = {}
        for field, (title, description) in _HOTKEYS.items():
            edit = ShortcutEdit(str(getattr(hotkeys, field)))
            edit.setAccessibleName(title)
            self._hotkey_fields[field] = edit
            section.add(SettingRow(title, description, edit))
        self._follow_keys = Toggle(hotkeys.follow_presentation_keys)
        section.add(
            SettingRow(
                "Follow PowerPoint and Keynote",
                "Notice the arrow and space keys you press in your slideshow. On macOS this "
                "needs Accessibility permission.",
                self._follow_keys,
            )
        )
        return section

    def _build_privacy(self) -> SettingsSection:
        privacy = self._settings.privacy
        section = SettingsSection(
            "privacy",
            "Privacy",
            "Your audio and transcripts never leave this computer. You choose everything else.",
        )
        self._provider = Select(_PROVIDER_TEXT, privacy.summary_provider)
        self._provider_row = section.add(SettingRow("Recovery summaries", "", self._provider))
        self._api_key = QLineEdit()
        self._api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key.setPlaceholderText("Paste your key")
        self._api_key.setMinimumWidth(240)
        self._api_row = section.add(
            SettingRow("API key", "Stored in your system keychain, never in a file.", self._api_key)
        )
        self._provider.currentIndexChanged.connect(self._update_provider_note)
        self._update_provider_note()
        self._history = Toggle(privacy.keep_history)
        section.add(
            SettingRow(
                "Keep session history",
                "Save reports on this computer so you can see your progress.",
                self._history,
            )
        )
        self._analytics = Toggle(privacy.usage_analytics)
        section.add(
            SettingRow(
                "Share anonymous usage statistics",
                "Counts and timings only: no text, audio or file names. Off unless you turn it on.",
                self._analytics,
            )
        )
        self._crashes = Toggle(privacy.crash_reports)
        section.add(
            SettingRow(
                "Offer to send crash reports",
                "If something breaks, you'll see the report and decide whether to send it.",
                self._crashes,
            )
        )
        self._updates = Toggle(self._settings.check_for_updates)
        section.add(
            SettingRow(
                "Check for new versions",
                "Looks up the latest release on GitHub. Sends no personal data.",
                self._updates,
            )
        )
        return section

    def _update_provider_note(self) -> None:
        provider = SummaryProvider(self._provider.currentData())
        if provider.is_cloud:
            text = (
                "When you skip a section, only those points' text is sent to this provider "
                "to write a summary."
            )
        elif provider is SummaryProvider.OLLAMA:
            text = "Uses Ollama running on this computer. Text stays here."
        else:
            text = "Built instantly from your own notes. Nothing leaves this computer."
        self._provider_row.description.setText(text)
        self._provider_row.description.setVisible(True)
        self._provider_row.description_text = text
        self._api_key.setEnabled(provider.is_cloud)
        self._api_row.setEnabled(provider.is_cloud)

    # ------------------------------------------------------------------ navigation

    def scroll_to(self, key: str) -> None:
        section = next(s for s in self.sections if s.key == key)
        self._scroll.verticalScrollBar().setValue(max(0, section.y() - SPACE.xl))
        for name, item in self._nav.items():
            item.set_selected(name == key)

    def _sync_nav(self, value: int) -> None:
        visible = [s for s in self.sections if s.isVisibleTo(self)]
        if not visible:
            for item in self._nav.values():
                item.set_selected(False)
            return
        key = visible[0].key
        for section in visible:
            if section.y() - SPACE.xxxl <= value:
                key = section.key
        bar = self._scroll.verticalScrollBar()
        if value >= bar.maximum() > 0:
            key = visible[-1].key
        for name, item in self._nav.items():
            item.set_selected(name == key)

    def _filter(self, query: str) -> None:
        total = 0
        for section in self.sections:
            count = section.filter(query)
            self._nav[section.key].setEnabled(count > 0)
            total += count
        self.no_results.setVisible(total == 0)
        self._scroll.verticalScrollBar().setValue(0)
        self._sync_nav(0)

    # ------------------------------------------------------------------ save

    def _save(self) -> None:
        provider = SummaryProvider(self._provider.currentData())
        key = self._api_key.text().strip()
        language = str(self._language.currentData())
        if language != "en" and str(self._model.currentData()).endswith(".en"):
            Dialog.inform(
                self,
                "Choose the multilingual model",
                "English-only speech models can't transcribe other languages. Pick "
                "“Multilingual” as the speech model, then save again.",
                tone="attention",
            )
            return
        if provider.is_cloud and key:
            from throughline.summary.providers import store_api_key

            try:
                store_api_key(provider, key)
            except ProviderError as exc:
                Dialog.inform(self, "Couldn't save the key", exc.user_text(), tone="attention")
                return
        current_settings = self._settings
        update = {
            "check_for_updates": self._updates.isChecked(),
            "speech": current_settings.speech.model_copy(
                update={
                    "model": self._model.currentData(),
                    "language": language,
                    "microphone": self._microphone.currentData(),
                }
            ),
            "tracking": current_settings.tracking.model_copy(
                update={
                    "sensitivity": self._sensitivity.currentData(),
                    "auto_advance": self._auto_advance.isChecked(),
                    "ghost_mode": self._ghost.isChecked(),
                }
            ),
            "overlay": current_settings.overlay.model_copy(
                update={
                    "opacity": self._opacity.value() / 100,
                    "text_scale": self._text_scale.value() / 100,
                    "compact": self._compact.isChecked(),
                    "click_through": self._click_through.isChecked(),
                }
            ),
            "hotkeys": current_settings.hotkeys.model_copy(
                update={
                    **{name: edit.text().strip() for name, edit in self._hotkey_fields.items()},
                    "follow_presentation_keys": self._follow_keys.isChecked(),
                }
            ),
            "privacy": current_settings.privacy.model_copy(
                update={
                    "summary_provider": provider,
                    "keep_history": self._history.isChecked(),
                    "usage_analytics": self._analytics.isChecked(),
                    "crash_reports": self._crashes.isChecked(),
                }
            ),
        }
        self._result = Settings.model_validate(
            current_settings.model_copy(update=update).model_dump()
        )
        self.accept()

    def result_settings(self) -> Settings:
        return self._result
