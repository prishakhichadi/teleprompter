from throughline.domain.events import SlideChangeSource
from throughline.slides.sync import SlideSync, is_presentation_app


class FakeProbe:
    def __init__(self, values, *, keep_last=False):
        self.values = list(values)
        self.keep_last = keep_last

    def current_slide(self):
        if len(self.values) == 1 and self.keep_last:
            return self.values[0]  # an app that stays open keeps answering
        return self.values.pop(0) if self.values else None


def test_presentation_app_detection() -> None:
    assert is_presentation_app("microsoft powerpoint")
    assert is_presentation_app("keynote")
    assert not is_presentation_app("slack")


def test_probe_reports_only_changes() -> None:
    seen = []
    sync = SlideSync(
        lambda i, s: seen.append((i, s)),
        lambda step: None,
        probe=FakeProbe([0, 0, 2]),
        follow_keys=False,
    )
    for _ in range(3):
        sync.poll_once()
    assert seen == [
        (0, SlideChangeSource.PRESENTATION_APP),
        (2, SlideChangeSource.PRESENTATION_APP),
    ]
    assert sync.probe_active


def test_keys_followed_only_in_presentation_app_without_probe() -> None:
    steps = []
    front = {"name": "keynote"}
    sync = SlideSync(
        lambda i, s: None,
        steps.append,
        probe=None,
        follow_keys=False,
        frontmost=lambda: front["name"],
    )
    sync._follow_keys = True
    sync.poll_once()
    sync.handle_key("right")
    sync.handle_key("page_up")
    sync.handle_key("space")  # typing key, not navigation
    front["name"] = "slack"
    sync.poll_once()
    sync.handle_key("right")
    assert steps == [1, -1]


def test_keys_with_modifiers_are_shortcuts_not_navigation() -> None:
    steps = []
    sync = SlideSync(
        lambda i, s: None, steps.append, follow_keys=False, frontmost=lambda: "keynote"
    )
    sync._follow_keys = True
    sync.poll_once()
    sync.handle_key("ctrl")
    sync.handle_key("alt")
    sync.handle_key("right")
    sync.handle_release("ctrl")
    sync.handle_release("alt")
    sync.handle_key("right")
    assert steps == [1]


def test_keys_ignored_while_probe_answers() -> None:
    steps = []
    sync = SlideSync(
        lambda i, s: None,
        steps.append,
        probe=FakeProbe([3]),
        follow_keys=False,
        frontmost=lambda: "keynote",
    )
    sync.poll_once()
    sync.handle_key("right")
    assert steps == []


def test_polling_thread_and_key_listener_lifecycle(monkeypatch) -> None:
    import threading

    from pynput import keyboard

    from throughline.slides import sync as sync_module

    created = []

    class FakeListener:
        def __init__(self, on_press, on_release) -> None:
            self.on_press = on_press
            self.on_release = on_release
            created.append(self)

        def start(self) -> None:
            pass

        def stop(self) -> None:
            pass

    monkeypatch.setattr(keyboard, "Listener", FakeListener)
    monkeypatch.setattr(sync_module, "POLL_INTERVAL_S", 0.01)
    seen = threading.Event()
    steps = []
    slide_sync = SlideSync(
        lambda i, s: seen.set(),
        steps.append,
        probe=FakeProbe([1], keep_last=True),
        frontmost=lambda: "keynote",
    )
    slide_sync.start()
    assert seen.wait(2)
    created[0].on_press(type("Key", (), {"name": "right"})())
    created[0].on_release(type("Key", (), {"name": "right"})())
    slide_sync.stop()
    assert steps == []  # probe answered, so keys are not double-counted


def test_default_probe_matches_platform() -> None:
    import sys

    from throughline.slides.sync import AppleScriptProbe, PowerPointComProbe, default_probe

    probe = default_probe()
    if sys.platform == "darwin":
        assert isinstance(probe, AppleScriptProbe)
    elif sys.platform == "win32":
        assert isinstance(probe, PowerPointComProbe)
    else:
        assert probe is None


def test_com_probe_without_comtypes_returns_none(monkeypatch) -> None:
    import builtins

    from throughline.slides.sync import PowerPointComProbe

    real_import = builtins.__import__

    def no_comtypes(name, *args, **kwargs):  # type: ignore[no-untyped-def]
        if name.startswith("comtypes"):
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_comtypes)
    assert PowerPointComProbe().current_slide() is None


def test_osascript_failures_return_none(monkeypatch) -> None:
    import subprocess

    from throughline.slides import sync as sync_module

    def fail(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise OSError("no osascript")

    monkeypatch.setattr(subprocess, "run", fail)
    assert sync_module._osascript("return 1") is None
    assert sync_module.AppleScriptProbe().current_slide() is None
