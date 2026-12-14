from __future__ import annotations

from pathlib import Path

import pytest

from throughline.domain.model import Importance
from throughline.errors import DeckImportError
from throughline.services.factory import (
    deck_hotwords,
    engine_config,
    load_deck,
    required_models,
    tracker_config,
)
from throughline.settings.model import Mode, Sensitivity, Settings

SAMPLE = Path(__file__).resolve().parents[2] / "src/throughline/resources/sample_deck.pptx"


def _settings(**updates: object) -> Settings:
    return Settings.model_validate(updates)


def test_live_mode_alerts_key_points_only() -> None:
    assert tracker_config(_settings(mode="live")).alert_min_tier is Importance.KEY
    assert tracker_config(_settings()).alert_min_tier is Importance.NORMAL


def test_sensitivity_and_calibration_shift_thresholds() -> None:
    base = tracker_config(Settings()).match_threshold
    strict = tracker_config(_settings(tracking={"sensitivity": Sensitivity.STRICT.value}))
    calibrated = tracker_config(_settings(tracking={"calibration_offset": -0.05}))
    assert strict.match_threshold > base
    assert calibrated.match_threshold == pytest.approx(base - 0.05)


def test_engine_config_follows_settings() -> None:
    config = engine_config(_settings(mode=Mode.LIVE.value, tracking={"auto_advance": True}))
    assert config.auto_advance
    assert not config.transcribe_partials


def test_required_models_switch_for_other_languages() -> None:
    english = required_models(Settings())
    other = required_models(_settings(speech={"model": "base", "language": "auto"}))
    assert english[0].key == "base.en"
    assert "multilingual" in other[1].key


def test_load_deck_and_hotwords() -> None:
    deck = load_deck(SAMPLE)
    words = deck_hotwords(deck)
    assert "Evapotranspiration" in words
    assert "Good" not in words
    assert len(words) <= 40


def test_load_deck_rejects_empty(tmp_path: Path) -> None:
    empty = tmp_path / "empty.txt"
    empty.write_text("   ")
    with pytest.raises(DeckImportError, match="no text"):
        load_deck(empty)
