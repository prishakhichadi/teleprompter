"""Local session history, so presenters can see themselves improve."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pathlib import Path

    from throughline.domain.analytics import SessionReport

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class HistoryEntry:
    session_id: str
    started: str
    deck_title: str
    mode: str
    duration_s: float
    coverage_ratio: float
    average_wpm: float
    fillers_per_minute: float
    missed_key: int
    deck_path: str = ""
    """Where the deck was opened from, so the home screen can reopen it."""
    slide_count: int = 0


class SessionHistory:
    """One JSON file per session in the user's data folder. Never leaves the device."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def save(
        self,
        session_id: str,
        started: str,
        mode: str,
        report: SessionReport,
        *,
        deck_path: str = "",
    ) -> Path:
        self._directory.mkdir(parents=True, exist_ok=True)
        entry = HistoryEntry(
            session_id,
            started,
            report.deck_title,
            mode,
            report.duration_s,
            report.coverage_ratio,
            report.average_wpm,
            report.fillers_per_minute,
            len(report.missed_key),
            deck_path,
            len(report.slides),
        )
        payload = {"entry": asdict(entry), "report": _jsonable(asdict(report))}
        path = self._directory / f"{session_id}.json"
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return path

    def entries(self, deck_title: str | None = None) -> list[HistoryEntry]:
        """Oldest first; optionally only sessions for one deck."""
        found: list[HistoryEntry] = []
        for path in sorted(self._directory.glob("*.json")):
            try:
                entry = HistoryEntry(**json.loads(path.read_text(encoding="utf-8"))["entry"])
            except (OSError, ValueError, KeyError, TypeError):
                logger.warning("Skipping unreadable history file %s", path.name)
                continue
            if deck_title is None or entry.deck_title == deck_title:
                found.append(entry)
        return found

    def clear(self) -> int:
        removed = 0
        for path in self._directory.glob("*.json"):
            path.unlink(missing_ok=True)
            removed += 1
        return removed


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if hasattr(value, "value"):  # enums
        return value.value
    return value
