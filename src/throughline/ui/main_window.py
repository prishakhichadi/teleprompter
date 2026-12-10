"""The main window: choose a deck, review it, rehearse or present, read the report."""

from __future__ import annotations

import logging
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING, Final

from PySide6.QtCore import QMarginsF, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPageLayout, QPageSize, QPdfWriter, QTextDocument
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QMainWindow,
    QPlainTextEdit,
    QProgressBar,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from throughline.branding import APP_NAME, FEEDBACK_URL
from throughline.domain.events import (
    AudioLevel,
    EngineState,
    EngineStateChanged,
    ErrorRaised,
    Event,
)
from throughline.domain.events import SlideChanged as SlideChangedEvent
from throughline.domain.model import Importance
from throughline.errors import DeckImportError, ThroughlineError
from throughline.report.render import to_html, to_markdown
from throughline.services.factory import load_deck
from throughline.services.history import SessionHistory
from throughline.settings.model import Mode
from throughline.slides.importers import SUPPORTED_SUFFIXES
from throughline.ui.components import Card, LevelMeter, button, hstack, label
from throughline.ui.kit.controls import SegmentedControl
from throughline.ui.kit.feedback import ToastHost
from throughline.ui.pages.home import HomePage, file_exists
from throughline.ui.session import SessionController
from throughline.ui.shell import AnimatedStack, Sidebar
from throughline.ui.tokens import SPACE

if TYPE_CHECKING:
    from PySide6.QtGui import QCloseEvent, QDragEnterEvent, QDropEvent

    from throughline.domain.analytics import SessionReport
    from throughline.domain.model import Deck
    from throughline.paths import AppPaths
    from throughline.settings.model import Settings
    from throughline.settings.store import SettingsStore

logger = logging.getLogger(__name__)

LONG_SCRIPT_POINTS: Final = 400
_FILE_FILTER: Final = (
    "Presentations and scripts (" + " ".join(f"*{s}" for s in SUPPORTED_SUFFIXES) + ")"
)


def sample_deck_path() -> Path:
    return Path(str(resources.files("throughline.resources") / "sample_deck.pptx"))


def page(*widgets: QWidget, grow: QWidget | None = None, spacing: int = SPACE.lg) -> QWidget:
    """A padded vertical page; ``grow`` takes the spare height, else it goes at the end."""
    container = QWidget()
    layout = QVBoxLayout(container)
    layout.setContentsMargins(SPACE.xxl, SPACE.xxl, SPACE.xxl, SPACE.xl)
    layout.setSpacing(spacing)
    for widget in widgets:
        layout.addWidget(widget, 1 if widget is grow else 0)
    if grow is None:
        layout.addStretch(1)
    return container


class MainWindow(QMainWindow):
    def __init__(
        self,
        settings: Settings,
        store: SettingsStore,
        paths: AppPaths,
        *,
        reduced_motion: bool,
    ) -> None:
        super().__init__()
        self._settings = settings
        self._store = store
        self._paths = paths
        self._reduced_motion = reduced_motion
        self._deck: Deck | None = None
        self._session: SessionController | None = None
        self._report: SessionReport | None = None
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(880, 600)
        self.setAcceptDrops(True)
        self._sidebar = Sidebar()
        self._sidebar.navigate.connect(self._navigate)
        self._sidebar.settings_requested.connect(self.open_settings)
        self._sidebar.feedback_requested.connect(
            lambda: QDesktopServices.openUrl(QUrl(FEEDBACK_URL))
        )
        self._privacy_badge = self._sidebar.privacy
        self._pages = AnimatedStack()
        shell = QWidget()
        row = QHBoxLayout(shell)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self._sidebar)
        row.addWidget(self._pages, 1)
        self.setCentralWidget(shell)
        self.toasts = ToastHost(shell)
        self._home = self._build_home()
        self._review = self._build_review()
        self._preparing = self._build_preparing()
        self._live = self._build_live()
        self._report_page = self._build_report()
        for widget in (self._home, self._review, self._preparing, self._live, self._report_page):
            self._pages.addWidget(widget)
        self._refresh_home()

    # ------------------------------------------------------------------ home

    def _build_home(self) -> HomePage:
        home = HomePage()
        home.new_requested.connect(self.choose_file)
        home.sample_requested.connect(lambda: self.open_deck(sample_deck_path()))
        home.deck_requested.connect(self._open_recent)
        return home

    def _open_recent(self, path: str, title: str) -> None:
        if file_exists(path):
            self.open_deck(Path(path))
            return
        self.toasts.show_toast(
            f"We can't find “{title}”",
            "It may have been moved or renamed. Open it again from its new place.",
            tone="attention",
            action=("Find it…", self.choose_file),
        )

    def _on_mode_changed(self, index: int) -> None:
        mode = Mode.REHEARSAL if index == 0 else Mode.LIVE
        self._settings = self._settings.model_copy(update={"mode": mode})
        self._store.save(self._settings)
        self._refresh_home()

    def _refresh_home(self) -> None:
        cloud = self._settings.cloud_enabled
        self._privacy_badge.set_text(
            "Cloud summaries on" if cloud else "Local only", "attention" if cloud else "accent"
        )
        self._privacy_badge.setToolTip(
            "When you skip a section, its text is sent to your chosen provider for a summary."
            if cloud
            else "Your audio, transcripts and script never leave this computer."
        )
        self._home.refresh(SessionHistory(self._paths.history).entries())
        self._sync_sidebar()

    def _sync_sidebar(self) -> None:
        sidebar = self._sidebar
        sidebar.set_available("editor", self._deck is not None)
        sidebar.set_available("live", self._session is not None and self._session.started)
        sidebar.set_available("report", self._report is not None)
        current = self._pages.currentWidget()
        keys: dict[QWidget | None, str] = {
            self._home: "home",
            self._review: "editor",
            self._preparing: "editor",
            self._live: "live",
            self._report_page: "report",
        }
        sidebar.select(keys.get(current, "home"))

    def _navigate(self, key: str) -> None:
        target = {
            "home": self._home,
            "editor": self._review,
            "live": self._live,
            "report": self._report_page,
        }[key]
        if key == "home":
            self._refresh_home()
        self._show(target)

    def _show(self, page: QWidget) -> None:
        order = [self._home, self._review, self._preparing, self._live, self._report_page]
        before = self._pages.currentWidget()
        direction = 1 if before not in order or order.index(page) >= order.index(before) else -1
        self._pages.show_page(page, direction)
        self._sync_sidebar()

    # ------------------------------------------------------------------ opening decks

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Open a deck or script", "", _FILE_FILTER)
        if path:
            self.open_deck(Path(path))

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802 - Qt override
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802 - Qt override
        urls = event.mimeData().urls()
        if urls and self._session is None:
            self.open_deck(Path(urls[0].toLocalFile()))

    def open_deck(self, path: Path, script: str | None = None) -> None:
        try:
            deck = load_deck(path, script)
        except DeckImportError as exc:
            self.toasts.show_toast("Couldn't open that file", exc.user_text(), tone="attention")
            return
        if deck.is_empty:
            self.toasts.show_toast(
                "Nothing to follow yet",
                "This deck has no speaker notes or slide text. Paste your script so "
                "Throughline knows what you plan to say.",
                tone="attention",
            )
        self._deck = deck
        self._show_review()

    # ------------------------------------------------------------------ review

    def _build_review(self) -> QWidget:
        self._review_title = label("", "title", wrap=True)
        self._review_summary = label("", "muted", wrap=True)
        self._points = QTreeWidget()
        self._points.setHeaderLabels(["Must say · Point", "Importance"])
        self._points.setColumnWidth(0, 520)
        self._points.setAccessibleName("Script points by slide")
        self._points.itemChanged.connect(self._on_point_checked)
        self._script_editor = QPlainTextEdit()
        self._script_editor.setPlaceholderText(
            "Optional: paste a separate script. Separate slides with a blank line, or start a "
            "block with “Slide 3:” to place it. Leave empty to use the speaker notes."
        )
        self._script_editor.setMaximumHeight(120)
        self._script_editor.setAccessibleName("Separate script")
        apply_script = button("Use this script", self._apply_script)
        start = button("Start", self.start_session, variant="primary")
        back = button("Back", lambda: self._navigate("home"))
        self._mode_control = SegmentedControl(
            ["Rehearse", "Present"],
            0 if self._settings.mode is Mode.REHEARSAL else 1,
            icons=["mic", "presentation"],
            accessible_name="Mode",
        )
        self._mode_control.changed.connect(self._on_mode_changed)
        hint = label(
            "Tick “must say” on points you can't afford to skip: they always alert, even in Live "
            "mode. Unticked points are weighted by how important they look.",
            "caption",
            wrap=True,
        )
        return page(
            self._review_title,
            self._review_summary,
            self._points,
            hint,
            self._script_editor,
            hstack(apply_script, None, self._mode_control, back, start),
            grow=self._points,
        )

    def _show_review(self) -> None:
        deck = self._deck
        if deck is None:
            return
        self._review_title.setText(deck.title)
        notes = sum(1 for p in deck.points if p.source.value != "slide")
        warning = (
            " That's a long script; consider marking must-say points so alerts stay focused."
            if len(deck.points) > LONG_SCRIPT_POINTS
            else ""
        )
        self._review_summary.setText(
            f"{len(deck.slides)} slides · {len(deck.points)} points to follow "
            f"({notes} from your notes or script).{warning}"
        )
        self._points.blockSignals(True)
        self._points.clear()
        for slide in deck.slides:
            parent = QTreeWidgetItem(self._points, [f"{slide.number}. {slide.title or 'Untitled'}"])
            parent.setFirstColumnSpanned(True)
            for point in deck.points_on(slide.index):
                item = QTreeWidgetItem(parent, [point.text, importance_label(point.tier)])
                item.setData(0, Qt.ItemDataRole.UserRole, point.id)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(
                    0, Qt.CheckState.Checked if point.must_say else Qt.CheckState.Unchecked
                )
                item.setToolTip(0, "Tick to mark as must say")
            parent.setExpanded(True)
        self._points.blockSignals(False)
        self._show(self._review)

    def _on_point_checked(self, item: QTreeWidgetItem, column: int) -> None:
        point_id = item.data(0, Qt.ItemDataRole.UserRole)
        if self._deck is None or column != 0 or not point_id:
            return
        must_say = item.checkState(0) == Qt.CheckState.Checked
        self._deck = self._deck.with_must_say([point_id], must_say)
        tier = self._deck.point(point_id).tier
        item.setText(1, "Must say" if must_say else importance_label(tier))

    def _apply_script(self) -> None:
        if self._deck is None or self._deck.source_path is None:
            return
        script = self._script_editor.toPlainText().strip() or None
        must_say = [p.id for p in self._deck.points if p.must_say]
        self.open_deck(Path(self._deck.source_path), script)
        if self._deck is not None and must_say:
            known = [pid for pid in must_say if pid in {p.id for p in self._deck.points}]
            self._deck = self._deck.with_must_say(known)
            self._show_review()

    # ------------------------------------------------------------------ preparing

    def _build_preparing(self) -> QWidget:
        self._prepare_title = label("Getting ready…", "title")
        self._prepare_detail = label(
            "The first run downloads two small models (about 275 MB). After that, Throughline "
            "works offline.",
            "muted",
            wrap=True,
        )
        self._prepare_bar = QProgressBar()
        self._prepare_bar.setRange(0, 100)
        self._prepare_bar.setAccessibleName("Preparation progress")
        self._prepare_step = label("", "caption")
        self._prepare_retry = button("Try again", self.start_session)
        self._prepare_retry.setVisible(False)
        back = button("Back", self._cancel_preparation)
        return page(
            self._prepare_title,
            self._prepare_detail,
            self._prepare_bar,
            self._prepare_step,
            hstack(self._prepare_retry, back, stretch_last=True),
        )

    def _current(self, sender: object) -> bool:
        """True when a signal comes from the live session, not an abandoned one."""
        return self._session is not None and sender is self._session

    def _drop_session(self) -> None:
        if self._session is not None:
            self._session.cancel()
            self._session.deleteLater()
            self._session = None

    def _cancel_preparation(self) -> None:
        if self._session is not None and not self._session.started:
            self._drop_session()
        self._show(self._review)

    def start_session(self) -> None:
        if self._deck is None:
            return
        if self._session is not None:
            if self._session.started:
                return  # a session is already running
            self._drop_session()
        self._prepare_retry.setVisible(False)
        self._prepare_title.setText("Getting ready…")
        self._prepare_bar.setRange(0, 0)
        self._prepare_step.setText("Loading the speech model")
        self._show(self._preparing)
        session = SessionController(
            self._deck,
            self._settings,
            self._store,
            self._paths,
            reduced_motion=self._reduced_motion,
            parent=self,
        )
        session.settings_changed.connect(self._on_session_settings)
        session.progress.connect(self._on_prepare_progress)
        session.failed.connect(self._on_prepare_failed)
        session.ready.connect(self._on_session_ready)
        session.engine_event.connect(self._on_session_event)
        session.finished.connect(self._on_session_finished)
        self._session = session
        session.prepare()

    def _on_session_settings(self, settings: Settings) -> None:
        if self._current(self.sender()):
            self._settings = settings

    def _on_prepare_progress(self, model: str, fraction: float, detail: str) -> None:
        if not self._current(self.sender()):
            return
        if fraction < 0:
            self._prepare_bar.setRange(0, 0)
        else:
            self._prepare_bar.setRange(0, 100)
            self._prepare_bar.setValue(round(fraction * 100))
        self._prepare_step.setText(f"Downloading the {model.lower()} model: {detail}")

    def _on_prepare_failed(self, message: str) -> None:
        if not self._current(self.sender()):
            return
        self._drop_session()
        self._on_prepare_failed_text(message)
        self._prepare_title.setText("Couldn't get ready")

    def _on_session_ready(self) -> None:
        if not self._current(self.sender()) or self._session is None:
            return
        try:
            self._session.start()
        except ThroughlineError as exc:
            self._drop_session()
            self._on_prepare_failed_text(exc.user_text())
            return
        self._live_status.setText("Listening. Start presenting whenever you're ready.")
        self._live_error.setVisible(False)
        if self._session.hotkey_error:
            self._live_error.setText(self._session.hotkey_error)
            self._live_error.setVisible(True)
        self._show(self._live)

    # ------------------------------------------------------------------ live

    def _build_live(self) -> QWidget:
        self._live_status = label("", "title", wrap=True)
        self._live_slide = label("", "muted")
        self._live_meter = LevelMeter()
        self._live_quiet = label(
            "We can't hear much. Move closer to the microphone or check the input in Settings.",
            "caption",
            wrap=True,
        )
        self._live_quiet.setVisible(False)
        self._live_error = label("", "caption", wrap=True)
        self._live_error.setVisible(False)
        self._pause_button = button("Pause listening", self._toggle_pause)
        controls = hstack(
            button("◀ Previous slide", self._previous_slide),
            button("Next slide ▶", self._next_slide),
            self._pause_button,
            button("Show/hide overlay", self._toggle_overlay),
            stretch_last=True,
        )
        keys = self._settings.hotkeys
        hint = label(
            f"Hotkeys work while your slides have focus: next {keys.next_slide}, previous "
            f"{keys.previous_slide}, pause {keys.pause_listening}, skip a point on purpose "
            f"{keys.skip_point}, show/hide overlay {keys.toggle_overlay}. "
            "Throughline also follows PowerPoint and Keynote slideshows automatically.",
            "caption",
            wrap=True,
        )
        stop = button("Finish and see report", self._stop_session, variant="primary")
        card = Card()
        for widget in (self._live_status, self._live_slide, self._live_meter, self._live_quiet):
            card.body.addWidget(widget)
        return page(card, controls, hint, self._live_error, hstack(None, stop))

    def _previous_slide(self) -> None:
        if self._session is not None:
            self._session.previous_slide()

    def _next_slide(self) -> None:
        if self._session is not None:
            self._session.next_slide()

    def _toggle_overlay(self) -> None:
        if self._session is not None:
            self._session.toggle_overlay()

    def _toggle_pause(self) -> None:
        if self._session is not None:
            self._session.toggle_pause()

    def _on_session_event(self, event: Event) -> None:
        if not self._current(self.sender()):
            return
        if isinstance(event, AudioLevel):
            self._live_meter.set_rms(event.rms)
            self._live_quiet.setVisible(self._live_meter.level < 0.15)
        elif isinstance(event, SlideChangedEvent) and self._deck is not None:
            slide = self._deck.slides[event.slide_index] if self._deck.slides else None
            self._live_slide.setText(
                f"Slide {event.slide_index + 1} of {len(self._deck.slides)}"
                + (f": {slide.title}" if slide and slide.title else "")
            )
        elif isinstance(event, EngineStateChanged):
            if event.state is EngineState.PAUSED:
                self._live_status.setText("Paused. Throughline isn't listening.")
                self._pause_button.setText("Resume listening")
            elif event.state is EngineState.LISTENING:
                self._live_status.setText("Listening.")
                self._pause_button.setText("Pause listening")
            elif event.state is EngineState.STOPPED:
                self._live_status.setText("Building your report…")
        elif isinstance(event, ErrorRaised):
            self._live_error.setText(f"{event.message} {event.fix}")
            self._live_error.setVisible(True)

    def _stop_session(self) -> None:
        if self._session is not None:
            self._live_status.setText("Finishing…")
            self._session.stop()

    # ------------------------------------------------------------------ report

    def _build_report(self) -> QWidget:
        self._report_view = QTextBrowser()
        self._report_view.setOpenExternalLinks(False)
        self._report_view.setAccessibleName("Session report")
        actions = hstack(
            button("Export Markdown…", self._export_markdown),
            button("Export PDF…", self._export_pdf),
            None,
            button("Home", self._go_home),
            button("Rehearse again", self.start_session, variant="primary"),
        )
        return page(
            label("Your report", "title"), self._report_view, actions, grow=self._report_view
        )

    def _on_prepare_failed_text(self, message: str) -> None:
        self._prepare_title.setText("Couldn't start")
        self._prepare_bar.setRange(0, 100)
        self._prepare_bar.setValue(0)
        self._prepare_step.setText(message)
        self._prepare_retry.setVisible(True)
        self._show(self._preparing)

    def _on_session_finished(self, report: SessionReport) -> None:
        if not self._current(self.sender()):
            return
        self._drop_session()
        self._report = report
        history = SessionHistory(self._paths.history).entries(report.deck_title)
        self._report_view.setHtml(to_html(report, history, cloud=self._settings.cloud_enabled))
        self._show(self._report_page)

    def _export_markdown(self) -> None:
        if self._report is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export report", f"{self._report.deck_title} report.md", "Markdown (*.md)"
        )
        if path:
            history = SessionHistory(self._paths.history).entries(self._report.deck_title)
            Path(path).write_text(
                to_markdown(self._report, history, cloud=self._settings.cloud_enabled),
                encoding="utf-8",
            )

    def _export_pdf(self) -> None:
        if self._report is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export report", f"{self._report.deck_title} report.pdf", "PDF (*.pdf)"
        )
        if path:
            history = SessionHistory(self._paths.history).entries(self._report.deck_title)
            export_pdf(
                to_html(self._report, history, cloud=self._settings.cloud_enabled), Path(path)
            )

    def _go_home(self) -> None:
        self._refresh_home()
        self._show(self._home)

    # ------------------------------------------------------------------ settings

    def open_settings(self) -> None:
        from throughline.ui.settings_dialog import SettingsDialog

        dialog = SettingsDialog(self._settings, self)
        if dialog.exec():
            self._settings = dialog.result_settings()
            self._store.save(self._settings)
            if self._session is not None:
                self._session.apply_settings(self._settings)
            self._refresh_home()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt override
        if self._session is not None:
            # Stop synchronously so the report is still saved to history.
            self._session.shutdown()
            self._drop_session()
        super().closeEvent(event)


def export_pdf(html_text: str, path: Path) -> None:
    """Render report HTML to an A4 PDF using Qt (no extra dependency)."""
    writer = QPdfWriter(str(path))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(18, 18, 18, 18), QPageLayout.Unit.Millimeter)
    document = QTextDocument()
    document.setHtml(html_text)
    document.print_(writer)


def importance_label(tier: Importance) -> str:
    return {Importance.KEY: "Key", Importance.NORMAL: "Normal", Importance.LOW: "Minor"}[tier]
