from __future__ import annotations

import io
import json
import urllib.error
from typing import Any

import pytest

from throughline.domain.model import Point, PointSource
from throughline.errors import ProviderError
from throughline.settings.model import PrivacySettings, SummaryProvider
from throughline.summary import providers
from throughline.summary.base import (
    ExtractiveSummarizer,
    RecoveryRequest,
    compress,
    point_line,
    rank_missed,
)


def _point(pid: str, text: str, importance: float = 0.8, *, must: bool = False, aliases=()):  # type: ignore[no-untyped-def]
    return Point(pid, 0, int(pid[-1]), text, PointSource.NOTES, importance, must, tuple(aliases))


def test_compress_strips_markers_and_trims() -> None:
    assert compress("Finally, the catch is maintenance.") == "Maintenance"
    long = " ".join(["word"] * 30)
    assert compress(long).endswith("…")
    assert len(compress(long).split()) == 14


def test_point_line_prefers_shorter_bullet() -> None:
    point = _point("p1", "Over its life every dollar comes back twofold", aliases=["$1 returns $2"])
    assert point_line(point) == "$1 returns $2"


def test_rank_missed_puts_must_say_first() -> None:
    a, b, c = _point("p1", "a", 0.9), _point("p2", "b", 0.5, must=True), _point("p3", "c", 0.95)
    assert [p.id for p in rank_missed([a, b, c])] == ["p2", "p3", "p1"]


def test_extractive_summary_is_short_and_local() -> None:
    summarizer = ExtractiveSummarizer()
    request = RecoveryRequest(
        "Costs", tuple(_point(f"p{i}", f"Point number {i}.") for i in range(5))
    )
    lines = summarizer.summarize(request)
    assert len(lines) == 3
    assert not summarizer.sends_data_off_device


class _Response(io.BytesIO):
    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def _fake_urlopen(body: dict[str, Any], seen: list[Any]):  # type: ignore[no-untyped-def]
    def urlopen(request: Any, timeout: float) -> _Response:
        seen.append(request)
        return _Response(json.dumps(body).encode())

    return urlopen


REQUEST = RecoveryRequest("Costs", (_point("p1", "Maintenance is the hidden cost"),))


def test_openai_summarizer_parses_lines(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Any] = []
    body = {"choices": [{"message": {"content": "1. Mention upkeep costs\n- Water young trees"}}]}
    monkeypatch.setattr(providers.urllib.request, "urlopen", _fake_urlopen(body, seen))
    summarizer = providers.OpenAISummarizer("sk-test", "gpt-test")
    assert summarizer.summarize(REQUEST) == ["Mention upkeep costs", "Water young trees"]
    assert summarizer.sends_data_off_device
    assert seen[0].headers["Authorization"] == "Bearer sk-test"
    assert "Maintenance" in json.loads(seen[0].data)["messages"][0]["content"]


def test_anthropic_and_ollama_summarizers(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Any] = []
    monkeypatch.setattr(
        providers.urllib.request,
        "urlopen",
        _fake_urlopen({"content": [{"type": "text", "text": "Say upkeep matters"}]}, seen),
    )
    assert providers.AnthropicSummarizer("k", "m").summarize(REQUEST) == ["Say upkeep matters"]
    monkeypatch.setattr(
        providers.urllib.request, "urlopen", _fake_urlopen({"response": "Line one"}, seen)
    )
    ollama = providers.OllamaSummarizer("http://127.0.0.1:11434/", "llama")
    assert ollama.summarize(REQUEST) == ["Line one"]
    assert not ollama.sends_data_off_device
    assert seen[-1].full_url == "http://127.0.0.1:11434/api/generate"


def test_provider_errors_are_friendly(monkeypatch: pytest.MonkeyPatch) -> None:
    def failing(request: Any, timeout: float) -> None:
        raise urllib.error.URLError("offline")

    monkeypatch.setattr(providers.urllib.request, "urlopen", failing)
    with pytest.raises(ProviderError) as info:
        providers.OllamaSummarizer("http://localhost:1", "m").summarize(REQUEST)
    assert "local summary" in info.value.fix
    with pytest.raises(ProviderError):
        providers.OllamaSummarizer("file:///etc", "m").summarize(REQUEST)


def test_create_summarizer_falls_back_without_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(providers, "load_api_key", lambda provider: None)
    cloud = PrivacySettings(summary_provider=SummaryProvider.ANTHROPIC)
    assert isinstance(providers.create_summarizer(cloud), ExtractiveSummarizer)
    monkeypatch.setattr(providers, "load_api_key", lambda provider: "key")
    assert isinstance(providers.create_summarizer(cloud), providers.AnthropicSummarizer)
    openai = PrivacySettings(summary_provider=SummaryProvider.OPENAI)
    assert isinstance(providers.create_summarizer(openai), providers.OpenAISummarizer)
    ollama = PrivacySettings(summary_provider=SummaryProvider.OLLAMA)
    assert isinstance(providers.create_summarizer(ollama), providers.OllamaSummarizer)
    assert isinstance(providers.create_summarizer(PrivacySettings()), ExtractiveSummarizer)
