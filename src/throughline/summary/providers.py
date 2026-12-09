"""Optional summary providers: Ollama (local) and OpenAI / Anthropic (cloud).

Cloud providers only run when the user opts in *and* has stored their own
API key in the OS keychain. Every request is a single short prompt; nothing
else from the session is sent. Requests use the standard library so no SDK
is bundled for a feature most users will never enable.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from typing import TYPE_CHECKING, Any, Final

from throughline.branding import APP_ID
from throughline.errors import ProviderError
from throughline.settings.model import SummaryProvider
from throughline.summary.base import MAX_LINES, ExtractiveSummarizer, compress, point_line

if TYPE_CHECKING:
    from throughline.settings.model import PrivacySettings
    from throughline.summary.base import RecoveryRequest, Summarizer

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_S: Final = 6.0
KEYCHAIN_SERVICE: Final = f"{APP_ID}-summary"


def build_prompt(request: RecoveryRequest) -> str:
    points = "\n".join(f"- {point_line(p)}" for p in request.missed)
    return (
        "A presenter just skipped these points from their slide"
        f" “{request.slide_title}”:\n{points}\n\n"
        f"Write at most {MAX_LINES} very short lines (under 12 words each) they could say "
        "right now to cover them naturally. Plain text, one line per point, no numbering, "
        f"in the language with code '{request.language}'."
    )


def parse_lines(text: str) -> list[str]:
    lines = [line.strip().lstrip("-•*0123456789. )").strip() for line in text.splitlines()]
    return [compress(line) for line in lines if line][:MAX_LINES]


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
    if not url.startswith(("http://", "https://")):
        raise ProviderError("The summary provider address is invalid.", fix="Check Settings.")
    data = json.dumps(payload).encode()
    request = urllib.request.Request(  # noqa: S310 - scheme checked above
        url, data=data, headers={"Content-Type": "application/json", **headers}, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_S) as response:  # noqa: S310
            body: dict[str, Any] = json.loads(response.read().decode())
            return body
    except urllib.error.HTTPError as exc:
        raise ProviderError(
            f"The summary provider answered with an error ({exc.code}).",
            fix="Check the API key and model name in Settings → Privacy.",
        ) from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ProviderError(
            "The summary provider couldn't be reached.",
            fix="Check your connection, or switch to the local summary.",
        ) from exc


class OllamaSummarizer:
    sends_data_off_device = False

    def __init__(self, base_url: str, model: str) -> None:
        self._url = base_url.rstrip("/") + "/api/generate"
        self._model = model

    @property
    def name(self) -> str:
        return f"Ollama ({self._model})"

    def summarize(self, request: RecoveryRequest) -> list[str]:
        payload = {"model": self._model, "prompt": build_prompt(request), "stream": False}
        return parse_lines(str(_post_json(self._url, payload, {}).get("response", "")))


class OpenAISummarizer:
    sends_data_off_device = True
    URL: Final = "https://api.openai.com/v1/chat/completions"

    def __init__(self, api_key: str, model: str) -> None:
        self._key = api_key
        self._model = model

    @property
    def name(self) -> str:
        return "OpenAI (cloud)"

    def summarize(self, request: RecoveryRequest) -> list[str]:
        payload = {
            "model": self._model,
            "messages": [{"role": "user", "content": build_prompt(request)}],
            "max_tokens": 120,
        }
        body = _post_json(self.URL, payload, {"Authorization": f"Bearer {self._key}"})
        return parse_lines(str(body["choices"][0]["message"]["content"]))


class AnthropicSummarizer:
    sends_data_off_device = True
    URL: Final = "https://api.anthropic.com/v1/messages"

    def __init__(self, api_key: str, model: str) -> None:
        self._key = api_key
        self._model = model

    @property
    def name(self) -> str:
        return "Anthropic (cloud)"

    def summarize(self, request: RecoveryRequest) -> list[str]:
        payload = {
            "model": self._model,
            "max_tokens": 120,
            "messages": [{"role": "user", "content": build_prompt(request)}],
        }
        headers = {"x-api-key": self._key, "anthropic-version": "2023-06-01"}
        body = _post_json(self.URL, payload, headers)
        text = "".join(block.get("text", "") for block in body.get("content", []))
        return parse_lines(text)


def load_api_key(provider: SummaryProvider) -> str | None:
    import keyring
    from keyring.errors import KeyringError

    try:
        return keyring.get_password(KEYCHAIN_SERVICE, provider.value)
    except KeyringError:
        logger.warning("OS keychain unavailable; cloud summaries disabled")
        return None


def store_api_key(provider: SummaryProvider, key: str) -> None:
    import keyring
    from keyring.errors import KeyringError

    try:
        if key:
            keyring.set_password(KEYCHAIN_SERVICE, provider.value, key)
        else:
            keyring.delete_password(KEYCHAIN_SERVICE, provider.value)
    except KeyringError as exc:
        raise ProviderError(
            "Couldn't save the key to your system keychain.",
            fix="Unlock your keychain (or install a keyring backend on Linux) and try again.",
        ) from exc


def create_summarizer(privacy: PrivacySettings) -> Summarizer:
    """The configured provider, falling back to local when it can't be used."""
    provider = privacy.summary_provider
    if provider is SummaryProvider.OLLAMA:
        return OllamaSummarizer(privacy.ollama_url, privacy.ollama_model)
    if provider.is_cloud:
        key = load_api_key(provider)
        if not key:
            logger.info("No API key stored for %s; using local summaries", provider.value)
            return ExtractiveSummarizer()
        if provider is SummaryProvider.OPENAI:
            return OpenAISummarizer(key, privacy.openai_model)
        return AnthropicSummarizer(key, privacy.anthropic_model)
    return ExtractiveSummarizer()
