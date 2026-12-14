from pathlib import Path
from uuid import uuid4

from throughline.ui.single_instance import SingleInstance, instance_key


def _key() -> str:
    return f"throughline-test-{uuid4().hex[:10]}"


_SECOND_LAUNCH = """
import sys
from PySide6.QtCore import QCoreApplication
from throughline.ui.single_instance import SingleInstance
app = QCoreApplication([])
sys.exit(0 if not SingleInstance(sys.argv[1]).claim() else 1)
"""


def test_second_launch_wakes_the_first_and_steps_aside(qtbot) -> None:
    import subprocess
    import sys

    key = _key()
    first = SingleInstance(key)
    try:
        assert first.claim()
        # A separate process, as in real use: the first copy must keep handling
        # events while the second waits for its reply.
        with qtbot.waitSignal(first.activated, timeout=15000):
            second = subprocess.Popen([sys.executable, "-c", _SECOND_LAUNCH, key])
        assert second.wait(timeout=15) == 0  # it found the first copy and stepped aside
    finally:
        first.release()


def test_key_is_free_again_once_the_first_copy_quits(qtbot) -> None:
    key = _key()
    first = SingleInstance(key)
    assert first.claim()
    first.release()
    second = SingleInstance(key)
    try:
        assert second.claim()
    finally:
        second.release()


def test_separate_data_folders_get_separate_keys(tmp_path: Path) -> None:
    assert instance_key(tmp_path / "a") != instance_key(tmp_path / "b")
    assert instance_key(tmp_path / "a") == instance_key(tmp_path / "a")
    assert instance_key(tmp_path).startswith("throughline-")


def test_relaunch_restores_a_minimised_main_window(qtbot, tmp_path: Path) -> None:
    from throughline.paths import AppPaths
    from throughline.settings.model import Settings
    from throughline.settings.store import SettingsStore
    from throughline.ui.app import _bring_forward
    from throughline.ui.main_window import MainWindow

    paths = AppPaths(tmp_path / "data", tmp_path / "cache", tmp_path / "logs")
    window = MainWindow(
        Settings(onboarding_complete=True),
        SettingsStore(paths.settings_file),
        paths,
        reduced_motion=True,
    )
    qtbot.addWidget(window)
    window.showMinimized()
    _bring_forward()
    assert window.isVisible()
    assert not window.isMinimized()
