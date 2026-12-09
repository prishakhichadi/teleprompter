"""End-to-end evaluation on synthesized talk audio with the real models.

Plays each ``eval/audio/<talk>.wav`` (see ``scripts/synthesize_talks.py``)
through the full engine: Silero VAD → endpointer → faster-whisper → matcher →
tracker. Slide changes are injected at the labelled times, as a slide-sync
source would. Reports alert precision/recall, coverage, word error rate and,
with ``--realtime``, end-of-phrase → position-update latency.

    uv run python eval/run_audio_eval.py --realtime
    uv run python eval/run_audio_eval.py --speech-model small.en --noise-snr 10
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness import ROOT, load_deck, load_talks
from throughline.audio.capture import ArraySource
from throughline.audio.vad import SileroVad
from throughline.domain.events import Event, PointMissed, PointRecovered, TranscriptUpdate
from throughline.domain.events import SlideChangeSource as Source
from throughline.domain.model import Importance
from throughline.matching.embedder import Model2VecEmbedder
from throughline.matching.matcher import ScriptMatcher
from throughline.models.registry import embedding_model, speech_model
from throughline.models.store import ModelStore
from throughline.services.engine import EngineConfig, SessionEngine
from throughline.services.event_bus import EventBus
from throughline.services.factory import deck_hotwords
from throughline.settings.defaults import DEFAULT_EMBEDDING_MODEL
from throughline.stt.recognizer import FasterWhisperRecognizer, RecognizerOptions

AUDIO_DIR = ROOT / "eval/audio"
HF_CACHE = Path.home() / ".cache/huggingface/hub"
_RANK = {Importance.LOW: 0, Importance.NORMAL: 1, Importance.KEY: 2}


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wav:
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
    return pcm.astype(np.float32) / 32768.0


def add_noise(audio: np.ndarray, snr_db: float, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    noise = np.cumsum(rng.standard_normal(len(audio))) * 0.02
    noise = (
        noise
        - np.convolve(noise, np.ones(400) / 400, mode="same")
        + rng.standard_normal(len(audio))
    )
    voiced = audio[np.abs(audio) > 1e-4]
    scale = np.sqrt(np.mean(voiced**2) / np.mean(noise**2) / 10 ** (snr_db / 10))
    return (audio + scale * noise).astype(np.float32)


class ScheduledSource(ArraySource):
    """Fires slide changes when playback reaches each labelled utterance."""

    def __init__(self, audio: np.ndarray, schedule: list[tuple[float, int]], realtime: bool):
        super().__init__(audio, realtime=realtime)
        self._schedule = sorted(schedule)
        self.engine: SessionEngine | None = None
        self._played = 0

    def read_frame(self, timeout: float) -> np.ndarray | None:
        frame = super().read_frame(timeout)
        if frame is not None:
            self._played += len(frame)
            now = self._played / 16_000
            while self._schedule and self._schedule[0][0] <= now and self.engine:
                _, slide = self._schedule.pop(0)
                self.engine.set_slide(slide, Source.MANUAL)
        return frame


def normalize(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9' ]", " ", text.lower().replace("-", " ")).split()


def word_error_rate(reference: str, hypothesis: str) -> float:
    ref, hyp = normalize(reference), normalize(hypothesis)
    previous = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        current = [i] + [0] * len(hyp)
        for j, h in enumerate(hyp, 1):
            current[j] = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (r != h))
        previous = current
    return previous[-1] / max(len(ref), 1)


def run(args: argparse.Namespace) -> dict[str, object]:
    store = ModelStore(HF_CACHE)
    speech_dir = store.ensure(speech_model(args.speech_model))
    embed_dir = store.ensure(embedding_model(DEFAULT_EMBEDDING_MODEL))
    embedder = Model2VecEmbedder(str(embed_dir))
    totals = {"alerts": 0, "true_alerts": 0, "truth": 0, "covered": 0, "said": 0}
    latencies: list[float] = []
    wers: list[float] = []
    transient = 0
    for talk in load_talks(args.talks or None):
        wav = AUDIO_DIR / f"{talk.name}.wav"
        if not wav.exists():
            print(f"skip {talk.name}: run scripts/synthesize_talks.py first", file=sys.stderr)
            continue
        timeline = json.loads((AUDIO_DIR / f"{talk.name}.timeline.json").read_text())
        audio = read_wav(wav)
        if args.noise_snr:
            audio = add_noise(audio, args.noise_snr)
        deck = load_deck(talk.deck)
        hotwords = deck_hotwords(deck) if args.hotwords else ()
        recognizer = FasterWhisperRecognizer(speech_dir, RecognizerOptions(hotwords=hotwords))
        recognizer.load()
        recognizer.warm_up()
        schedule = [
            (entry["start_s"] - 0.3, u.slide)
            for entry, u in zip(timeline, talk.utterances, strict=True)
        ]
        source = ScheduledSource(audio, schedule, realtime=args.realtime)
        bus = EventBus()
        events: list[Event] = []
        bus.subscribe(events.append)
        engine = SessionEngine(
            deck,
            bus=bus,
            source=source,
            vad=SileroVad(),
            recognizer=recognizer,
            matcher=ScriptMatcher(deck, embedder),
            config=EngineConfig(transcribe_partials=False),
        )
        source.engine = engine
        engine.start()
        while not source.exhausted:
            time.sleep(0.05)
        log = engine.stop(timeout=120)
        latencies += engine.latencies

        missed = set(log.missed) - log.covered
        truth = {p for p in talk.expected_missed if _RANK[deck.point(p).tier] >= 1}
        said = {c for u in talk.utterances for c in u.covers}
        totals["alerts"] += len(missed)
        totals["true_alerts"] += len(missed & truth)
        totals["truth"] += len(truth)
        totals["covered"] += len(log.covered & said)
        totals["said"] += len(said)
        recovered = {e.point_id for e in events if isinstance(e, PointRecovered)}
        transient += len({e.point_id for e in events if isinstance(e, PointMissed)} & recovered)
        hypothesis = " ".join(
            e.text for e in events if isinstance(e, TranscriptUpdate) and e.is_final
        )
        wers.append(word_error_rate(" ".join(u.text for u in talk.utterances), hypothesis))
        if args.verbose:
            print(f"\n{talk.name}: alerts={sorted(missed)} truth={sorted(truth)}")
            print(f"  transcript: {hypothesis[:300]}…")

    def ratio(a: int, b: int) -> float:
        return round(a / b, 4) if b else 1.0

    result: dict[str, object] = {
        "speech_model": args.speech_model,
        "noise_snr_db": args.noise_snr,
        "hotwords": args.hotwords,
        "alert_precision": ratio(totals["true_alerts"], totals["alerts"]),
        "alert_recall": ratio(totals["true_alerts"], totals["truth"]),
        "coverage_recall": ratio(totals["covered"], totals["said"]),
        "transient_alerts": transient,
        "word_error_rate": round(float(np.mean(wers)), 4) if wers else None,
    }
    if args.realtime and latencies:
        result["latency_p50_s"] = round(float(np.percentile(latencies, 50)), 3)
        result["latency_p95_s"] = round(float(np.percentile(latencies, 95)), 3)
        result["latency_max_s"] = round(float(np.max(latencies)), 3)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--speech-model", default="base.en")
    parser.add_argument("--realtime", action="store_true")
    parser.add_argument("--noise-snr", type=float, default=0.0)
    parser.add_argument("--no-hotwords", dest="hotwords", action="store_false")
    parser.add_argument("--talks", nargs="*")
    parser.add_argument("--verbose", action="store_true")
    print(json.dumps(run(parser.parse_args()), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
