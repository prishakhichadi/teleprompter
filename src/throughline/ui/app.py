"""Application start-up: settings, theme, onboarding, main window, background checks."""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox, QPlainTextEdit

from throughline import __version__
from throughline.branding import APP_ID, APP_NAME, ORGANIZATION
from throughline.services.crash import CrashReporter, issue_url
from throughline.services.telemetry import Telemetry
from throughline.settings.store import SettingsStore
from throughline.ui.assets import load_fonts
from throughline.ui.motion import set_reduced_motion
from throughline.ui.platform import prefers_reduced_motion
from throughline.ui.theme import manager
from throughline.ui.tokens import ThemeMode

if TYPE_CHECKING:
    from pathlib import Path

    from throughline.paths import AppPaths
    from throughline.services.updates import Release

logger = logging.getLogger(__name__)


def system_theme() -> ThemeMode:
    hints = QGuiApplication.styleHints()
    return ThemeMode.DARK if hints.colorScheme() == Qt.ColorScheme.Dark else ThemeMode.LIGHT


class _UpdateNotifier(QObject):
    found = Signal(object)


def run(paths: AppPaths, argv: list[str]) -> int:
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORGANIZATION)
    app.setApplicationVersion(__version__)
    app.setDesktopFileName(APP_ID)
    load_fonts()
    app.setWindowIcon(QIcon.fromTheme("audio-input-microphone"))
    app.setStyle("Fusion")  # identical widget metrics on every OS; the theme does the rest
    reduced_motion = prefers_reduced_motion()
    set_reduced_motion(reduced_motion)  # every animation in the kit checks this
    manager().apply(app, system_theme())
    QGuiApplication.styleHints().colorSchemeChanged.connect(
        lambda _scheme: manager().apply(app, system_theme())
    )

    crashes = CrashReporter(paths.logs / "crashes", __version__)
    crashes.install()
    store = SettingsStore(paths.settings_file)
    settings = store.load()
    telemetry = Telemetry(
        paths.data / "usage-queue.jsonl", enabled=settings.privacy.usage_analytics
    )
    telemetry.track("app_started", version=__version__)

    from throughline.ui.main_window import MainWindow, sample_deck_path

    open_sample = False
    if not settings.onboarding_complete:
        from throughline.ui.onboarding import Onboarding

        onboarding = Onboarding(settings, paths)
        if onboarding.exec():
            settings = onboarding.result_settings()
            store.save(settings)
            open_sample = onboarding.wants_sample
            telemetry.track("onboarding_completed")

    window = MainWindow(settings, store, paths, reduced_motion=reduced_motion)
    window.resize(880, 680)
    window.show()
    if open_sample:
        window.open_deck(sample_deck_path())
    if settings.privacy.crash_reports:
        _offer_crash_reports(crashes, window)
    notifier = _UpdateNotifier()
    if settings.check_for_updates:
        notifier.found.connect(lambda release: _show_update(release, window))
        _check_updates_in_background(notifier)
    return app.exec()


def _check_updates_in_background(notifier: _UpdateNotifier) -> None:
    def work() -> None:
        from throughline.services.updates import latest_release

        release = latest_release(__version__)
        if release is not None:
            notifier.found.emit(release)

    threading.Thread(target=work, name="update-check", daemon=True).start()


def _show_update(release: Release, parent: object) -> None:
    from PySide6.QtWidgets import QWidget

    answer = QMessageBox.information(
        parent if isinstance(parent, QWidget) else None,
        "Update available",
        f"{APP_NAME} {release.version} is available (you have {__version__}).",
        QMessageBox.StandardButton.Open | QMessageBox.StandardButton.Close,
    )
    if answer == QMessageBox.StandardButton.Open:
        QDesktopServices.openUrl(QUrl(release.url))


def _offer_crash_reports(crashes: CrashReporter, parent: object) -> None:
    from PySide6.QtWidgets import QWidget

    for path in crashes.pending()[-1:]:
        report = _read(path)
        box = QMessageBox(parent if isinstance(parent, QWidget) else None)
        box.setWindowTitle("Throughline closed unexpectedly")
        box.setText(
            "Would you like to report it? Review the details below first: they contain no "
            "audio, and your home folder name is removed, but an error message can include "
            "a file name or a few words of text. Reporting opens a pre-filled GitHub issue "
            "that you can edit before submitting."
        )
        details = QPlainTextEdit(report)
        details.setReadOnly(True)
        box.layout().addWidget(details)  # type: ignore[union-attr]
        report_button = box.addButton("Review and report…", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Don't report", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is report_button:
            QDesktopServices.openUrl(QUrl(issue_url(report)))
    for path in crashes.pending():
        crashes.dismiss(path)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""
