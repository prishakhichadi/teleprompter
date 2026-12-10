import pytest
from PySide6.QtWidgets import QDialog, QWidget

from throughline.ui.kit.feedback import Dialog, ToastHost
from throughline.ui.motion import set_reduced_motion

pytestmark = pytest.mark.gui


@pytest.fixture(autouse=True)
def _instant_motion():
    set_reduced_motion(True)
    yield
    set_reduced_motion(False)


def test_toasts_stack_and_dismiss(qtbot) -> None:
    window = QWidget()
    qtbot.addWidget(window)
    window.resize(800, 600)
    window.show()
    host = ToastHost(window)
    first = host.show_toast("Saved", "Your settings are saved.", tone="success")
    second = host.show_toast("Couldn't open that file", "Try a .pptx.", tone="attention")
    assert host.toasts() == [first, second]
    assert host.isVisible()
    assert second.geometry().top() > first.geometry().top()
    first.dismiss()
    assert host.toasts() == [second]
    second.dismiss()
    assert host.toasts() == []
    assert not host.isVisible()


def test_toast_action_runs_and_dismisses(qtbot) -> None:
    window = QWidget()
    qtbot.addWidget(window)
    window.resize(800, 600)
    window.show()
    ran = []
    host = ToastHost(window)
    toast = host.show_toast("Report saved", action=("Open", lambda: ran.append(1)))
    toast.findChildren(type(toast.findChild(QWidget)))  # children exist
    from throughline.ui.kit.buttons import Button

    action = next(b for b in toast.findChildren(Button) if b.text() == "Open")
    action.click()
    assert ran == [1]
    assert host.toasts() == []


def test_dialog_confirm_and_cancel(qtbot) -> None:
    window = QWidget()
    qtbot.addWidget(window)
    window.resize(800, 600)
    window.show()
    dialog = Dialog(
        window,
        "Finish this rehearsal?",
        "We'll build your report.",
        confirm="Finish",
        cancel="Keep going",
    )
    dialog.open()
    assert dialog.cancel_button is not None
    dialog.confirm_button.click()
    assert dialog.result() == QDialog.DialogCode.Accepted
    dialog = Dialog(
        window, "Delete?", "", confirm="Delete", cancel="Cancel", confirm_variant="danger"
    )
    dialog.open()
    dialog.cancel_button.click()
    assert dialog.result() == QDialog.DialogCode.Rejected


def test_dialog_class_helpers(qtbot, monkeypatch) -> None:
    monkeypatch.setattr(Dialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    assert Dialog.confirm(None, "Sure?", "Really.", confirm="Yes")
    Dialog.inform(None, "Done", "All good.")
