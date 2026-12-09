"""Load, migrate and atomically save settings as JSON."""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError

from throughline.settings.model import SETTINGS_VERSION, Settings

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

logger = logging.getLogger(__name__)


def _migrate_v1(data: dict[str, Any]) -> dict[str, Any]:
    """v1 stored a flat ``threshold`` and ``whisper_model``; v2 uses sections."""
    migrated: dict[str, Any] = {key: value for key, value in data.items() if key != "version"}
    if "whisper_model" in migrated:
        model = migrated.pop("whisper_model")
        migrated.setdefault("speech", {})["model"] = f"{model}.en" if "." not in model else model
    if "threshold" in migrated:
        # v1 thresholds were MiniLM similarities; only keep the user's intent.
        threshold = float(migrated.pop("threshold"))
        sensitivity = "relaxed" if threshold < 0.4 else "strict" if threshold > 0.5 else "balanced"
        migrated.setdefault("tracking", {})["sensitivity"] = sensitivity
    migrated["version"] = 2
    return migrated


_MIGRATIONS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {1: _migrate_v1}


def migrate(data: dict[str, Any]) -> dict[str, Any]:
    """Apply migrations until ``data`` is at ``SETTINGS_VERSION``."""
    version = int(data.get("version", 1))
    if version > SETTINGS_VERSION:
        logger.warning("Settings are from a newer version (%d); using defaults", version)
        return {}
    while version < SETTINGS_VERSION:
        data = _MIGRATIONS[version](data)
        version = int(data["version"])
    return data


class SettingsStore:
    """Reads and writes ``settings.json``. Invalid files are backed up, never lost."""

    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> Settings:
        if not self._path.exists():
            return Settings()
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise TypeError("settings root must be an object")
            return Settings.model_validate(migrate(raw))
        except (OSError, ValueError, TypeError, ValidationError) as exc:
            backup = self._path.with_suffix(".invalid.json")
            logger.warning("Settings unreadable (%s); moved to %s", exc, backup.name)
            try:
                self._path.replace(backup)
            except OSError:
                logger.exception("Could not back up unreadable settings")
            return Settings()

    def save(self, settings: Settings) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        temporary.write_text(settings.model_dump_json(indent=2), encoding="utf-8")
        temporary.replace(self._path)
