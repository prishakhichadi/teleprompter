import pytest
from PySide6.QtCore import Qt

from throughline.ui.kit.controls import LabeledSlider, SegmentedControl, Toggle
from throughline.ui.motion import set_reduced_motion

pytestmark = pytest.mark.gui


@pytest.fixture(autouse=True)
def _instant_motion():
    set_reduced_motion(True)
    yield
    set_reduced_motion(False)


def test_toggle_flips_on_click(qtbot) -> None:
    toggle = Toggle(False, accessible_name="Ghost presenter")
    qtbot.addWidget(toggle)
    toggle.show()
    with qtbot.waitSignal(toggle.toggled):
        qtbot.mouseClick(toggle, Qt.MouseButton.LeftButton)
    assert toggle.isChecked()
    assert toggle.accessibleName() == "Ghost presenter"
    assert not toggle.grab().isNull()


def test_segmented_control_click_and_keys(qtbot) -> None:
    control = SegmentedControl(["Rehearse", "Present"], 0, icons=["mic", "presentation"])
    qtbot.addWidget(control)
    control.show()
    seen = []
    control.changed.connect(seen.append)
    qtbot.keyClick(control, Qt.Key.Key_Right)
    assert control.current_index() == 1
    qtbot.keyClick(control, Qt.Key.Key_Right)
    assert control.current_index() == 1
    qtbot.mouseClick(
        control,
        Qt.MouseButton.LeftButton,
        pos=control.rect().topLeft() + control.rect().center() / 4,
    )
    assert control.current_index() == 0
    assert seen == [1, 0]
    control.set_current_index(5)
    assert control.current_index() == 0


def test_labeled_slider_shows_its_value(qtbot) -> None:
    slider = LabeledSlider(30, 100, 92, format_value=lambda v: f"{v} %")
    qtbot.addWidget(slider)
    assert slider.readout() == "92 %"
    with qtbot.waitSignal(slider.valueChanged):
        slider.setValue(60)
    assert slider.value() == 60
    assert slider.readout() == "60 %"
    slider.show()
    slider.slider.setFocus()
    assert not slider.grab().isNull()
