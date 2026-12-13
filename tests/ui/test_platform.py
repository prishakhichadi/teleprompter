import ctypes
import types

from throughline.branding import WINDOWS_APP_USER_MODEL_ID
from throughline.ui import platform


def test_windows_gets_the_shortcuts_taskbar_identity(monkeypatch) -> None:
    seen: list[str] = []
    shell32 = types.SimpleNamespace(SetCurrentProcessExplicitAppUserModelID=seen.append)
    monkeypatch.setattr(ctypes, "windll", types.SimpleNamespace(shell32=shell32), raising=False)
    monkeypatch.setattr(platform, "current_platform", lambda: "win32")
    platform.set_windows_app_id()
    assert seen == [WINDOWS_APP_USER_MODEL_ID]


def test_taskbar_identity_is_left_alone_elsewhere(monkeypatch) -> None:
    monkeypatch.delattr(ctypes, "windll", raising=False)
    monkeypatch.setattr(platform, "current_platform", lambda: "darwin")
    platform.set_windows_app_id()  # no windll here: must not touch it
