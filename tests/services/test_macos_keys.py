from __future__ import annotations

import contextlib
import sys
import threading
import types
from typing import TYPE_CHECKING

from throughline.services.macos_keys import prepare_keyboard_listeners

if TYPE_CHECKING:
    from collections.abc import Iterator

    import pytest


def _fake_pynput(monkeypatch: pytest.MonkeyPatch, lookups: list[str]) -> types.ModuleType:
    @contextlib.contextmanager
    def keycode_context() -> Iterator[str]:
        lookups.append(threading.current_thread().name)
        yield "layout"

    util = types.ModuleType("pynput._util.darwin")
    util.keycode_context = keycode_context  # type: ignore[attr-defined]
    keyboard = types.ModuleType("pynput.keyboard._darwin")
    keyboard.keycode_context = keycode_context  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pynput._util.darwin", util)
    monkeypatch.setitem(sys.modules, "pynput.keyboard._darwin", keyboard)
    monkeypatch.setattr(sys, "platform", "darwin")
    return keyboard


def test_nothing_to_prepare_off_macos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    assert prepare_keyboard_listeners()


def test_listener_thread_reuses_the_layout_read_on_the_main_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lookups: list[str] = []
    keyboard = _fake_pynput(monkeypatch, lookups)

    assert prepare_keyboard_listeners()
    seen: list[str] = []

    def listener_run() -> None:
        with keyboard.keycode_context() as context:
            seen.append(context)

    thread = threading.Thread(target=listener_run, name="listener")
    thread.start()
    thread.join()

    assert seen == ["layout"]
    assert lookups == [threading.main_thread().name]  # never looked up off the main thread


def test_refuses_off_the_main_thread(monkeypatch: pytest.MonkeyPatch) -> None:
    lookups: list[str] = []
    _fake_pynput(monkeypatch, lookups)
    results: list[bool] = []

    thread = threading.Thread(target=lambda: results.append(prepare_keyboard_listeners()))
    thread.start()
    thread.join()

    assert results == [False]
    assert lookups == []


def test_a_failed_layout_lookup_means_no_listener(monkeypatch: pytest.MonkeyPatch) -> None:
    keyboard = _fake_pynput(monkeypatch, [])

    @contextlib.contextmanager
    def broken() -> Iterator[str]:
        raise OSError("no input source")
        yield ""  # pragma: no cover

    sys.modules["pynput._util.darwin"].keycode_context = broken  # type: ignore[attr-defined]
    original = keyboard.keycode_context

    assert not prepare_keyboard_listeners()
    assert keyboard.keycode_context is original
