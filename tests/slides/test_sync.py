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


class _ComError(Exception):
    """Stands in for ``comtypes.COMError``, which is not an ``OSError``."""


class _FakePowerPoint:
    """The dynamic-dispatch shape of ``PowerPoint.Application`` that the probe uses."""

    def __init__(self, position: int) -> None:
        self.position = position
        self.closed = False

    @property
    def SlideShowWindows(self):  # noqa: N802 - COM property name
        if self.closed:
            raise _ComError("The RPC server is unavailable.")
        view = type("View", (), {"CurrentShowPosition": self.position})()
        window = type("Window", (), {"View": view})()
        return type("Windows", (), {"Count": 1, "Item": lambda _self, n: window})()


def _fake_comtypes(monkeypatch, running):
    """Install a fake ``comtypes``; ``running`` is the list GetActiveObject pops from."""
    import sys
    import types

    calls = {"init": 0, "connect": []}
    comtypes = types.ModuleType("comtypes")
    client = types.ModuleType("comtypes.client")

    def co_initialize() -> None:
        calls["init"] += 1

    def get_active_object(progid, interface=None, dynamic=False):  # type: ignore[no-untyped-def]
        calls["connect"].append((progid, dynamic))
        if not running:
            raise OSError("Operation unavailable")
        return running.pop(0)

    comtypes.COMError = _ComError  # type: ignore[attr-defined]
    comtypes.CoInitialize = co_initialize  # type: ignore[attr-defined]
    comtypes.client = client  # type: ignore[attr-defined]
    client.GetActiveObject = get_active_object  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "comtypes", comtypes)
    monkeypatch.setitem(sys.modules, "comtypes.client", client)
    return calls


def test_com_probe_reads_the_slideshow_without_generated_wrappers(monkeypatch) -> None:
    from throughline.slides.sync import PowerPointComProbe

    calls = _fake_comtypes(monkeypatch, [_FakePowerPoint(position=3)])
    probe = PowerPointComProbe()
    assert probe.current_slide() == 2
    assert probe.current_slide() == 2
    # Dynamic dispatch: a frozen app can't write comtypes' generated modules.
    assert calls["connect"] == [("PowerPoint.Application", True)]


def test_com_probe_initialises_com_on_its_own_thread(monkeypatch) -> None:
    import threading

    from throughline.slides.sync import PowerPointComProbe

    calls = _fake_comtypes(monkeypatch, [_FakePowerPoint(position=1)])
    probe = PowerPointComProbe()
    worker = threading.Thread(target=lambda: [probe.current_slide() for _ in range(3)])
    worker.start()
    worker.join()
    # The polling thread isn't the one that imported comtypes, so COM isn't set
    # up there unless the probe does it, once.
    assert calls["init"] == 1


def test_com_probe_reconnects_after_powerpoint_closes(monkeypatch) -> None:
    from throughline.slides.sync import PowerPointComProbe

    first, second = _FakePowerPoint(position=2), _FakePowerPoint(position=5)
    _fake_comtypes(monkeypatch, [first, second])
    probe = PowerPointComProbe()
    assert probe.current_slide() == 1
    first.closed = True
    assert probe.current_slide() is None  # COMError, not OSError: must not escape
    assert probe.current_slide() == 4


def test_polling_survives_an_unexpected_probe_error() -> None:
    import threading

    seen = threading.Event()

    class Flaky:
        def __init__(self) -> None:
            self.calls = 0

        def current_slide(self):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("probe broke")
            return 3

    sync = SlideSync(lambda i, s: seen.set(), lambda step: None, probe=Flaky(), follow_keys=False)
    sync.start()
    try:
        assert seen.wait(3)  # the thread kept polling after the first error
    finally:
        sync.stop()


def test_osascript_failures_return_none(monkeypatch) -> None:
    import subprocess

    from throughline.slides import sync as sync_module

    def fail(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise OSError("no osascript")

    monkeypatch.setattr(subprocess, "run", fail)
    assert sync_module._osascript("return 1") is None
    assert sync_module.AppleScriptProbe().current_slide() is None


class _FakeOsascript:
    """Answers the probe's scripts by app, recording how often each was asked."""

    def __init__(self, **answers: object) -> None:
        self.answers = answers
        self.calls: dict[str, int] = {}

    def __call__(self, script: str):  # type: ignore[no-untyped-def]
        from throughline.slides.sync import ScriptResult

        app = "Keynote" if "Keynote" in script else "PowerPoint"
        self.calls[app] = self.calls.get(app, 0) + 1
        answer = self.answers.get(app, ScriptResult(ok=True, output=""))
        assert isinstance(answer, ScriptResult)
        return answer


def test_apple_script_probe_reads_powerpoint_and_drops_a_missing_keynote() -> None:
    from throughline.slides.sync import AppleScriptProbe, ScriptResult

    run = _FakeOsascript(
        Keynote=ScriptResult(ok=False, error='syntax error: Can’t get application id "x". (-1728)'),
        PowerPoint=ScriptResult(ok=True, output="3"),
    )
    probe = AppleScriptProbe(run)
    assert probe.current_slide() == 2
    assert probe.current_slide() == 2
    # Not installed: asked once, not twice a second for the whole talk.
    assert run.calls == {"Keynote": 1, "PowerPoint": 2}
    assert probe.denied == []


def test_apple_script_probe_reports_an_app_the_user_wont_allow() -> None:
    from throughline.slides.sync import AppleScriptProbe, ScriptResult

    denied = "Not authorized to send Apple events to Microsoft PowerPoint. (-1743)"
    run = _FakeOsascript(PowerPoint=ScriptResult(ok=False, error=denied))
    probe = AppleScriptProbe(run)
    assert probe.current_slide() is None
    assert probe.current_slide() is None
    assert probe.denied == ["PowerPoint"]
    assert run.calls["PowerPoint"] == 1


def test_apple_scripts_need_no_system_events_permission() -> None:
    """Checking whether an app runs through System Events asked for a second
    Automation permission; ``application id … is running`` needs none."""
    from throughline.slides.sync import _MAC_APPS, _slide_script

    for bundle_id, query in _MAC_APPS.values():
        script = _slide_script(bundle_id, query)
        assert "System Events" not in script
        assert f'application id "{bundle_id}" is running' in script


def test_slide_sync_reports_each_denied_app_once() -> None:
    from throughline.slides.sync import SlideSync

    class Probe:
        def __init__(self) -> None:
            self.denied: list[str] = []

        def current_slide(self) -> int | None:
            return None

    probe = Probe()
    reported: list[str] = []
    sync = SlideSync(
        lambda *_: None, lambda _: None, probe=probe, follow_keys=False, on_denied=reported.append
    )
    sync.poll_once()
    probe.denied = ["PowerPoint"]
    sync.poll_once()
    sync.poll_once()
    assert reported == ["PowerPoint"]
