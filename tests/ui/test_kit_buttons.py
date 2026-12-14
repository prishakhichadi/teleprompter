import pytest
from PySide6.QtCore import Qt

from throughline.ui.kit import buttons
from throughline.ui.kit.buttons import Button, IconButton, Keycaps, shortcut_keys, shortcut_text
from throughline.ui.motion import Tween, reduced_motion, set_reduced_motion

pytestmark = pytest.mark.gui


@pytest.fixture(autouse=True)
def _instant_motion():
    set_reduced_motion(True)
    yield
    set_reduced_motion(False)


def test_button_variants_paint_and_click(qtbot) -> None:
    clicks = []
    for variant in buttons.VARIANTS:
        button = Button("Start", lambda: clicks.append(1), variant=variant, icon="play")
        qtbot.addWidget(button)
        button.show()
        assert button.grab().width() > 0
        qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    assert len(clicks) == len(buttons.VARIANTS)


def test_button_size_is_stable_across_states(qtbot) -> None:
    button = Button("Finish", variant="primary", hint="Ctrl+Return")
    qtbot.addWidget(button)
    before = button.sizeHint()
    button.setFocus()
    button.setEnabled(False)
    assert button.sizeHint() == before
    assert button.sizeHint().height() == 32 + 2 * buttons.FOCUS_PAD


def test_icon_button_is_square_and_named(qtbot) -> None:
    button = IconButton("settings", tooltip="Settings")
    qtbot.addWidget(button)
    hint = button.sizeHint()
    assert hint.width() == hint.height()
    assert button.accessibleName() == "Settings"


def test_shortcut_keys_on_mac(monkeypatch) -> None:
    monkeypatch.setattr(buttons, "current_platform", lambda: "darwin")
    assert shortcut_keys("Ctrl+K") == ["⌘", "K"]
    assert shortcut_keys("<ctrl>+<alt>+<right>") == ["⌃", "⌥", "→"]
    assert shortcut_text("Ctrl+Shift+P") == "⌘⇧P"


def test_shortcut_keys_on_windows(monkeypatch) -> None:
    monkeypatch.setattr(buttons, "current_platform", lambda: "win32")
    assert shortcut_keys("Ctrl+K") == ["Ctrl", "K"]
    assert shortcut_keys("<ctrl>+<alt>+o") == ["Ctrl", "Alt", "O"]
    assert shortcut_text("<cmd>+<page_down>") == "Win+PgDn"


def test_keycaps_size_grows_with_keys(qtbot) -> None:
    small, big = Keycaps("K"), Keycaps("Ctrl+Shift+K")
    qtbot.addWidget(small)
    qtbot.addWidget(big)
    assert big.sizeHint().width() > small.sizeHint().width()
    small.set_shortcut("Ctrl+Alt+Shift+K")
    assert small.sizeHint().width() >= big.sizeHint().width()


def test_tween_jumps_under_reduced_motion(qtbot) -> None:
    owner = Button("x")
    qtbot.addWidget(owner)
    tween = Tween(owner)
    seen = []
    tween.changed.connect(seen.append)
    tween.to(1.0)
    assert reduced_motion()
    assert tween.value == 1.0
    assert seen == [1.0]
