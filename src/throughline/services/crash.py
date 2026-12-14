"""Crash capture with consent: write locally, offer to report on next launch.

Nothing is ever sent automatically. When the user has opted in to crash
reports, the next launch shows the (redacted) report and lets them open a
pre-filled GitHub issue themselves.
"""

from __future__ import annotations

import logging
import platform
import sys
import time
import traceback
import urllib.parse
from pathlib import Path
from typing import TYPE_CHECKING, Final

from throughline.branding import REPOSITORY_URL

if TYPE_CHECKING:
    from types import TracebackType

logger = logging.getLogger(__name__)

MAX_REPORT_CHARS: Final = 5000
MAX_ISSUE_BODY_CHARS: Final = 1800
"""GitHub rejects very long URLs; the tail of a traceback is the useful part."""
CRASH_SUFFIX: Final = ".crash.txt"


def redact(text: str, home: Path | None = None) -> str:
    """Replace the user's home folder (which contains their user name) with '~'."""
    home_text = str(home or Path.home())
    return text.replace(home_text, "~") if home_text and home_text != "/" else text


def format_report(
    exc_type: type[BaseException],
    exc: BaseException,
    tb: TracebackType | None,
    version: str,
) -> str:
    trace = "".join(traceback.format_exception(exc_type, exc, tb))
    header = (
        f"Version: {version}\nPython: {platform.python_version()}\n"
        f"OS: {platform.system()} {platform.release()} ({platform.machine()})\n\n"
    )
    return redact(header + trace)[-MAX_REPORT_CHARS:]


class CrashReporter:
    def __init__(self, directory: Path, version: str) -> None:
        self._directory = directory
        self._version = version

    def install(self) -> None:
        previous = sys.excepthook

        def hook(
            exc_type: type[BaseException], exc: BaseException, tb: TracebackType | None
        ) -> None:
            self.record(exc_type, exc, tb)
            previous(exc_type, exc, tb)

        sys.excepthook = hook

    def record(
        self, exc_type: type[BaseException], exc: BaseException, tb: TracebackType | None
    ) -> Path | None:
        logger.critical("Unhandled exception", exc_info=(exc_type, exc, tb))
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            path = self._directory / f"{time.strftime('%Y%m%d-%H%M%S')}{CRASH_SUFFIX}"
            path.write_text(format_report(exc_type, exc, tb, self._version), encoding="utf-8")
        except OSError:
            return None
        return path

    def pending(self) -> list[Path]:
        return sorted(self._directory.glob(f"*{CRASH_SUFFIX}"))

    def dismiss(self, path: Path) -> None:
        path.unlink(missing_ok=True)


def issue_url(report: str) -> str:
    """A pre-filled 'new issue' link; the user reviews it before submitting."""
    query = urllib.parse.urlencode(
        {
            "title": "Crash report",
            "labels": "crash",
            "body": (
                "What were you doing when it happened?\n\n"
                f"```\n{report[-MAX_ISSUE_BODY_CHARS:]}\n```"
            ),
        }
    )
    return f"{REPOSITORY_URL}/issues/new?{query}"
