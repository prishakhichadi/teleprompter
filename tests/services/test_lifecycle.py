import json
import sys
from pathlib import Path

from throughline.services.crash import CrashReporter, format_report, issue_url, redact
from throughline.services.hotkeys import HotkeyActions, bindings
from throughline.services.telemetry import Telemetry, sanitize
from throughline.services.updates import is_newer, parse_release, parse_version
from throughline.settings.model import HotkeySettings


def test_version_comparison() -> None:
    assert parse_version("v1.2.3-beta") == (1, 2, 3)
    assert is_newer("0.3.0", "0.2.9")
    assert not is_newer("v0.2.0", "0.2.0")
    assert parse_release({"tag_name": "v1.0.0", "html_url": "https://x"}).version == "1.0.0"
    assert parse_release({"tag_name": "v1.0.0", "html_url": "https://x", "draft": True}) is None
    assert parse_release({}) is None


def test_crash_reports_are_redacted_and_local(tmp_path: Path) -> None:
    home = Path.home()
    assert redact(f"{home}/secret/talk.pptx") == "~/secret/talk.pptx"
    reporter = CrashReporter(tmp_path, "0.2.0")
    exc = ValueError(f"boom in {home}")
    path = reporter.record(type(exc), exc, None)
    assert path is not None
    text = path.read_text(encoding="utf-8")
    assert "Version: 0.2.0" in text
    assert str(home) not in text
    assert reporter.pending() == [path]
    assert "issues/new?" in issue_url(text)
    reporter.dismiss(path)
    assert reporter.pending() == []


def test_format_report_is_bounded() -> None:
    exc = RuntimeError("x" * 20000)
    assert len(format_report(type(exc), exc, None, "1")) <= 5000


def test_crash_hook_chains_previous(tmp_path: Path, monkeypatch) -> None:
    seen = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: seen.append(args[0]))
    CrashReporter(tmp_path, "1").install()
    sys.excepthook(KeyError, KeyError("k"), None)
    assert seen == [KeyError]
    assert len(list(tmp_path.glob("*.crash.txt"))) == 1


def test_telemetry_is_opt_in_and_allow_listed(tmp_path: Path) -> None:
    queue = tmp_path / "q.jsonl"
    off = Telemetry(queue, enabled=False)
    assert not off.track("app_started")
    on = Telemetry(queue, enabled=True)
    assert not on.track("deck_opened")
    assert on.track("session_finished", mode="live", slides=12, deck="/Users/me/secret.pptx")
    record = json.loads(on.queued()[0])
    assert record["mode"] == "live"
    assert record["slides"] == 12
    assert "deck" not in record
    on.clear()
    assert on.queued() == []


def test_sanitize_drops_non_scalars_and_truncates() -> None:
    assert sanitize({"os": "x" * 100, "mode": ["a"], "coverage": 0.12345}) == {
        "os": "x" * 24,
        "coverage": 0.12,
    }


def test_hotkey_bindings_skip_blank_and_duplicates() -> None:
    calls: list[str] = []
    actions = HotkeyActions(*(lambda n=n: calls.append(n) for n in ("t", "n", "p", "pause", "s")))
    settings = HotkeySettings(next_slide="<ctrl>+<alt>+o", skip_point="")
    mapping = bindings(settings, actions)
    assert "" not in mapping
    mapping["<ctrl>+<alt>+o"]()
    assert calls == ["t"]
