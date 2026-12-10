import pytest
from PySide6.QtCore import Qt

from throughline import system
from throughline.ui.kit.inputs import SearchField, Select, ShortcutEdit, TextArea, pynput_combo

pytestmark = pytest.mark.gui


def test_select_holds_values(qtbot) -> None:
    select = Select({"en": "English", "es": "Spanish"}, "es")
    qtbot.addWidget(select)
    assert select.currentData() == "es"
    select.show()
    assert not select.grab().isNull()


def test_search_field_is_named(qtbot) -> None:
    field = SearchField("Search settings")
    qtbot.addWidget(field)
    assert field.accessibleName() == "Search settings"
    assert field.isClearButtonEnabled()


def test_pynput_combo_needs_a_modifier(monkeypatch) -> None:
    monkeypatch.setattr(system, "current_platform", lambda: "win32")
    ctrl_alt = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
    assert pynput_combo(Qt.Key.Key_O, ctrl_alt) == "<ctrl>+<alt>+o"
    assert pynput_combo(Qt.Key.Key_Right, ctrl_alt) == "<ctrl>+<alt>+<right>"
    assert pynput_combo(Qt.Key.Key_O, Qt.KeyboardModifier.NoModifier) is None
    assert pynput_combo(Qt.Key.Key_Control, ctrl_alt) is None


def test_pynput_combo_swaps_command_and_control_on_mac(monkeypatch) -> None:
    monkeypatch.setattr(system, "current_platform", lambda: "darwin")
    assert pynput_combo(Qt.Key.Key_K, Qt.KeyboardModifier.ControlModifier) == "<cmd>+k"
    assert pynput_combo(Qt.Key.Key_K, Qt.KeyboardModifier.MetaModifier) == "<ctrl>+k"


def test_shortcut_edit_records_and_cancels(qtbot, monkeypatch) -> None:
    monkeypatch.setattr(system, "current_platform", lambda: "win32")
    edit = ShortcutEdit("<ctrl>+<alt>+o")
    qtbot.addWidget(edit)
    edit.show()
    qtbot.mouseClick(edit, Qt.MouseButton.LeftButton)
    assert edit.recording
    qtbot.keyClick(edit, Qt.Key.Key_Escape)
    assert not edit.recording
    assert edit.text() == "<ctrl>+<alt>+o"
    qtbot.keyClick(edit, Qt.Key.Key_Return)
    with qtbot.waitSignal(edit.changed) as blocker:
        qtbot.keyClick(edit, Qt.Key.Key_N, Qt.KeyboardModifier.ControlModifier)
    assert blocker.args == ["<ctrl>+n"]
    assert edit.text() == "<ctrl>+n"


def test_text_area_applies_script_line_height(qtbot) -> None:
    area = TextArea("Paste your script")
    qtbot.addWidget(area)
    area.setPlainText("Slide 1: hello\nSecond line")
    block = area.document().firstBlock().blockFormat()
    assert block.lineHeight() == pytest.approx(160)
    assert area.toPlainText().startswith("Slide 1")
