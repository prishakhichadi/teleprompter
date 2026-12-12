"""The macOS menu bar mirrors the command palette."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from PySide6.QtGui import QAction, QKeySequence

from throughline.paths import AppPaths
from throughline.settings.model import Settings
from throughline.settings.store import SettingsStore

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def window(qtbot, tmp_path: Path):  # type: ignore[no-untyped-def]
    from throughline.ui.main_window import MainWindow

    paths = AppPaths(tmp_path / "data", tmp_path / "cache", tmp_path / "logs")
    window = MainWindow(
        Settings(onboarding_complete=True),
        SettingsStore(paths.settings_file),
        paths,
        reduced_motion=True,
        native_menus=True,
    )
    qtbot.addWidget(window)
    return window


def _actions(window) -> dict[str, QAction]:  # type: ignore[no-untyped-def]
    found: dict[str, QAction] = {}
    for menu in window.menu_bar.findChildren(type(window.menu_bar.actions()[0].menu())):
        for action in menu.actions():
            if action.text():
                found[action.text()] = action
    return found


def test_mac_menus_have_the_standard_items(window) -> None:  # type: ignore[no-untyped-def]
    menus = [action.text() for action in window.menu_bar.actions()]
    assert menus == ["Throughline", "File", "Session", "Go", "Window", "Help"]
    actions = _actions(window)
    assert actions["About Throughline"].menuRole() is QAction.MenuRole.AboutRole
    assert actions["Settings…"].menuRole() is QAction.MenuRole.PreferencesRole
    assert actions["Settings…"].shortcut() == QKeySequence("Ctrl+,")
    assert actions["Minimize"].shortcut() == QKeySequence("Ctrl+M")
    assert "Close Window" in actions
    assert "Send Feedback…" in actions


def test_menu_items_follow_what_the_palette_offers(window) -> None:  # type: ignore[no-untyped-def]
    from throughline.ui.main_window import sample_deck_path

    window.menu_bar.refresh()
    actions = _actions(window)
    assert actions["New Presentation…"].isEnabled()
    assert not actions["Export Report as PDF…"].isEnabled()
    assert not actions["Script"].isEnabled()
    window.open_deck(sample_deck_path())
    window.menu_bar.refresh()
    actions = _actions(window)
    assert actions["Script"].isEnabled()
    # The start item takes the palette's wording, which follows the mode.
    assert "Start rehearsal" in actions
    assert actions["Start rehearsal"].shortcut() == QKeySequence("Ctrl+Return")


def test_a_menu_shortcut_does_nothing_when_its_command_isnt_offered(window) -> None:  # type: ignore[no-untyped-def]
    from throughline.ui.menubar import MENUS

    finish = next(item for item in MENUS["Session"] if item.label == "Finish and See Report")
    assert window.menu_bar.run(finish) is False


def test_the_window_leaves_menu_shortcuts_to_the_menu_bar(window) -> None:  # type: ignore[no-untyped-def]
    """Two bindings for one key are ambiguous in Qt, and then neither fires."""
    from throughline.ui.menubar import MENU_SHORTCUTS

    window_keys = set(window.shortcut_keys())
    menu_keys = {
        QKeySequence(k).toString(QKeySequence.SequenceFormat.PortableText) for k in MENU_SHORTCUTS
    }
    assert not window_keys & (menu_keys | {"Ctrl+K"})


def test_other_platforms_get_no_menu_bar(qtbot, tmp_path) -> None:  # type: ignore[no-untyped-def]
    from throughline.ui.main_window import MainWindow

    paths = AppPaths(tmp_path / "data", tmp_path / "cache", tmp_path / "logs")
    window = MainWindow(
        Settings(onboarding_complete=True),
        SettingsStore(paths.settings_file),
        paths,
        reduced_motion=True,
        native_menus=False,
    )
    qtbot.addWidget(window)
    assert window.menu_bar is None
    assert "Ctrl+O" in window.shortcut_keys()
