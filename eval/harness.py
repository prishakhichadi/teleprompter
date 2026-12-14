"""Offline evaluation of the matching pipeline on labelled talk fixtures.

A fixture is a deck plus a list of utterances, each labelled with the slide
on screen and the point ids it covers (empty for ad-libs). The harness
replays the utterances through the real ``ScriptMatcher`` and ``Tracker`` and
reports:

* **position accuracy** - after an on-script utterance, the tracker's current
  point is one of the points that utterance covers;
* **ad-lib stability** - after an ad-lib, the position did not move;
* **alert precision / recall** - final "missed" alerts against the points the
  speaker truly never said (recall counts only points the tracker is
  configured to alert on, i.e. not trivial greetings);
* **transient alerts** - alerts later withdrawn because the point was said;
* **coverage recall** - covered points among those truly said.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from throughline.domain.deck_builder import build_deck
from throughline.domain.events import PointMissed, PointRecovered, SlideChangeSource
from throughline.domain.model import Importance, Slide
from throughline.domain.tracker import Tracker, TrackerConfig
from throughline.matching.matcher import ScriptMatcher
from throughline.slides.pptx_loader import load_pptx_slides

if TYPE_CHECKING:
    from throughline.domain.model import Deck
    from throughline.matching.embedder import Embedder

ROOT = Path(__file__).resolve().parents[1]
TALKS_DIR = ROOT / "eval/fixtures/talks"
SAMPLE_DECK = ROOT / "src/throughline/resources/sample_deck.pptx"
DECK_SPECS_DIR = ROOT / "eval/fixtures/decks"
_TIER_RANK = {Importance.LOW: 0, Importance.NORMAL: 1, Importance.KEY: 2}


@dataclass(frozen=True)
class Utterance:
    slide: int
    text: str
    covers: tuple[str, ...]


@dataclass(frozen=True)
class Talk:
    name: str
    deck: str
    utterances: tuple[Utterance, ...]
    expected_missed: frozenset[str]

    @classmethod
    def load(cls, path: Path) -> Talk:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            name=path.stem,
            deck=data["deck"],
            utterances=tuple(
                Utterance(u["slide"], u["text"], tuple(u["covers"])) for u in data["utterances"]
            ),
            expected_missed=frozenset(data["expected_missed"]),
        )


@dataclass
class TalkResult:
    name: str
    on_script: int = 0
    on_script_correct: int = 0
    adlibs: int = 0
    adlibs_stable: int = 0
    alerts: set[str] = field(default_factory=set)
    alertable_truth: set[str] = field(default_factory=set)
    transient_alerts: int = 0
    covered: set[str] = field(default_factory=set)
    truly_said: set[str] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)

    @property
    def true_alerts(self) -> int:
        return len(self.alerts & self.alertable_truth)


def load_talks(names: list[str] | None = None) -> list[Talk]:
    paths = sorted(TALKS_DIR.glob("*.json"))
    talks = [Talk.load(p) for p in paths]
    return [t for t in talks if names is None or t.name in names]


def load_deck(name: str) -> Deck:
    """``sample`` is the bundled .pptx; other names are JSON specs in fixtures/decks."""
    if name == "sample":
        return build_deck(load_pptx_slides(SAMPLE_DECK))
    spec = json.loads((DECK_SPECS_DIR / f"{name}.json").read_text(encoding="utf-8"))
    slides = [
        Slide(i, s["title"], tuple(s["bullets"]), s["notes"]) for i, s in enumerate(spec["slides"])
    ]
    return build_deck(slides, title=spec["title"])


def validate_labels(talk: Talk, deck: Deck) -> None:
    known = {p.id for p in deck.points}
    labelled = {c for u in talk.utterances for c in u.covers} | talk.expected_missed
    unknown = labelled - known
    if unknown:
        raise ValueError(f"{talk.name}: unknown point ids in labels: {sorted(unknown)}")
    said = {c for u in talk.utterances for c in u.covers}
    overlap = said & talk.expected_missed
    if overlap:
        raise ValueError(f"{talk.name}: points both said and missed: {sorted(overlap)}")


def run_talk(
    talk: Talk,
    deck: Deck,
    embedder: Embedder,
    config: TrackerConfig,
    *,
    slide_sync: bool,
) -> TalkResult:
    validate_labels(talk, deck)
    matcher = ScriptMatcher(deck, embedder)
    tracker = Tracker(deck, config)
    result = TalkResult(talk.name)
    min_rank = _TIER_RANK[config.alert_min_tier]
    result.alertable_truth = {
        pid for pid in talk.expected_missed if _TIER_RANK[deck.point(pid).tier] >= min_rank
    }
    result.truly_said = {c for u in talk.utterances for c in u.covers}
    clock = 0.0
    events = []
    for utterance in talk.utterances:
        clock += 1.0
        if slide_sync:
            events += tracker.set_slide(utterance.slide, clock, SlideChangeSource.MANUAL)
        before = tracker.position
        for fragment in matcher.score_transcript(utterance.text):
            events += tracker.update(fragment.scores, clock)
        current = tracker.current_point
        if utterance.covers:
            result.on_script += 1
            if current is not None and current.id in utterance.covers:
                result.on_script_correct += 1
            else:
                result.errors.append(
                    f"{utterance.text!r}: expected {list(utterance.covers)}, "
                    f"got {current.id if current else None}"
                )
        else:
            result.adlibs += 1
            if tracker.position == before:
                result.adlibs_stable += 1
            else:
                result.errors.append(f"ad-lib moved position: {utterance.text!r} -> {current}")
    events += tracker.finish(clock + 1.0)
    result.alerts = set(tracker.missed_ids())
    recovered = {e.point_id for e in events if isinstance(e, PointRecovered)}
    reported = {e.point_id for e in events if isinstance(e, PointMissed)}
    result.transient_alerts = len(reported & recovered)
    result.covered = set(tracker.covered_ids())
    return result


@dataclass(frozen=True)
class Summary:
    position_accuracy: float
    adlib_stability: float
    alert_precision: float
    alert_recall: float
    coverage_recall: float
    transient_alerts: int

    def as_dict(self) -> dict[str, float]:
        return {
            "position_accuracy": round(self.position_accuracy, 4),
            "adlib_stability": round(self.adlib_stability, 4),
            "alert_precision": round(self.alert_precision, 4),
            "alert_recall": round(self.alert_recall, 4),
            "coverage_recall": round(self.coverage_recall, 4),
            "transient_alerts": self.transient_alerts,
        }


def summarize(results: list[TalkResult]) -> Summary:
    def ratio(numerator: int, denominator: int) -> float:
        return numerator / denominator if denominator else 1.0

    alerts = sum(len(r.alerts) for r in results)
    true_alerts = sum(r.true_alerts for r in results)
    truth = sum(len(r.alertable_truth) for r in results)
    return Summary(
        position_accuracy=ratio(
            sum(r.on_script_correct for r in results), sum(r.on_script for r in results)
        ),
        adlib_stability=ratio(
            sum(r.adlibs_stable for r in results), sum(r.adlibs for r in results)
        ),
        alert_precision=ratio(true_alerts, alerts),
        alert_recall=ratio(true_alerts, truth),
        coverage_recall=ratio(
            sum(len(r.covered & r.truly_said) for r in results),
            sum(len(r.truly_said) for r in results),
        ),
        transient_alerts=sum(r.transient_alerts for r in results),
    )
