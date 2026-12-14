"""Check GitHub Releases for a newer version. Sends no personal data."""

from __future__ import annotations

import json
import logging
import re
import urllib.request
from dataclasses import dataclass
from typing import Final
from urllib.error import URLError

from throughline.branding import APP_ID, REPOSITORY_URL

logger = logging.getLogger(__name__)

TIMEOUT_S: Final = 4.0
_REPO = REPOSITORY_URL.removeprefix("https://github.com/")
RELEASES_API: Final = f"https://api.github.com/repos/{_REPO}/releases/latest"


@dataclass(frozen=True, slots=True)
class Release:
    version: str
    url: str


def parse_version(text: str) -> tuple[int, ...]:
    """'v1.2.3' → (1, 2, 3). Non-numeric suffixes are ignored."""
    numbers = re.findall(r"\d+", text.split("-", 1)[0].split("+", 1)[0])
    return tuple(int(n) for n in numbers[:3])


def is_newer(candidate: str, current: str) -> bool:
    return parse_version(candidate) > parse_version(current)


def parse_release(payload: dict[str, object]) -> Release | None:
    tag = payload.get("tag_name")
    url = payload.get("html_url")
    if not isinstance(tag, str) or not isinstance(url, str) or payload.get("draft"):
        return None
    return Release(tag.lstrip("v"), url)


def latest_release(current_version: str) -> Release | None:
    """The latest release if it is newer than ``current_version``; ``None`` otherwise
    (including on any network error: update checks must never get in the way)."""
    request = urllib.request.Request(
        RELEASES_API,
        headers={"Accept": "application/vnd.github+json", "User-Agent": APP_ID},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310
            payload = json.loads(response.read().decode("utf-8"))
    except (URLError, OSError, ValueError):
        logger.debug("Update check failed", exc_info=True)
        return None
    release = parse_release(payload) if isinstance(payload, dict) else None
    if release and is_newer(release.version, current_version):
        return release
    return None
