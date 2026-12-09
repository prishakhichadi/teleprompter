# Architecture

Throughline is a Python application in four layers. Dependencies point
downwards only; the domain layer has no I/O and imports nothing but NumPy.

```mermaid
flowchart TD
    subgraph UI["ui (PySide6)"]
        MW[MainWindow] --> SC[SessionController]
        SC --> OV[OverlayWindow]
        OB[Onboarding]
        SD[SettingsDialog]
    end
    subgraph Services["services"]
        ENG[SessionEngine<br/>audio + processing threads]
        BUS[EventBus]
        FAC[PipelineBuilder / factory]
        HIS[History · Calibration · Hotkeys<br/>Updates · Crash · Telemetry]
    end
    subgraph Adapters["adapters"]
        MIC[audio.MicrophoneSource]
        VAD[audio.SileroVad]
        STT[stt.FasterWhisperRecognizer]
        EMB[matching.Model2VecEmbedder]
        IMP[slides.importers]
        SYNC[slides.SlideSync]
        SUM[summary providers]
        MOD[models.ModelStore]
    end
    subgraph Domain["domain (pure)"]
        DM[Deck · Point · Slide]
        TR[Tracker]
        AN[analytics → SessionReport]
        SEG[segmentation · importance]
    end
    SC -- "Qt queued signal (EventBridge)" --> BUS
    ENG -- typed events --> BUS
    FAC --> ENG
    ENG --> MIC & VAD & STT & EMB & SUM
    ENG --> TR
    SYNC --> ENG
    IMP --> DM
    TR --> DM
```

## Data flow during a session

1. `MicrophoneSource` delivers 16 kHz mono frames (resampling if the device
   can't) into a bounded queue that drops the oldest audio rather than lag.
2. The **audio thread** runs Silero VAD per 32 ms frame and an `Endpointer`
   that closes a phrase after 0.45 s of silence (max 10 s).
3. The **processing thread** transcribes each phrase once with faster-whisper,
   splits it into fragments, scores them against every point's phrasings with
   `ScriptMatcher`, and feeds the scores to the `Tracker`.
4. The tracker emits `PositionChanged`, `PointCovered`, `PointMissed`,
   `PointRecovered`, `SlideAdvanceSuggested`; the engine adds `GhostSummary`
   when a key section is skipped.
5. Events go through the `EventBus`. The UI subscribes via `EventBridge`,
   which hops to the Qt thread. The overlay derives what to show with the pure
   reducer in `ui/overlay_model.py`.
6. On stop, the engine returns a `SessionLog`; `domain.analytics.build_report`
   turns it into a `SessionReport`, saved to local history and rendered by
   `report/render.py`.

Slide changes from PowerPoint/Keynote, keys, hotkeys and buttons all become
engine commands on the same ordered queue as speech, so they never race.

## Key interfaces (Protocols)

| Protocol | Production | Test double |
|---|---|---|
| `AudioSource` | `MicrophoneSource` | `ArraySource` |
| `VoiceActivityDetector` | `SileroVad` | `EnergyVad` (tests) |
| `SpeechRecognizer` | `FasterWhisperRecognizer` | `ScriptedRecognizer` (tests) |
| `Embedder` | `Model2VecEmbedder` | `BagOfWordsEmbedder` (tests/fakes.py) |
| `Summarizer` | `ExtractiveSummarizer`, Ollama/OpenAI/Anthropic | extractive |
| `SlidePositionProbe` | `AppleScriptProbe`, `PowerPointComProbe` | `FakeProbe` (tests) |

## Where things live

| Path | What |
|---|---|
| `src/throughline/branding.py` | Product name, tagline, URLs: rename here |
| `src/throughline/domain/` | Model, segmentation, importance, tracker, analytics |
| `src/throughline/services/` | Engine, event bus, factory (composition root), app services |
| `src/throughline/settings/` | Versioned pydantic settings and migrations |
| `src/throughline/ui/` | Theme tokens, components, overlay, windows |
| `eval/` | Labelled talks, harness, regression baseline, audio eval |
| `docs/adr/` | Architecture decisions with benchmarks |
| `packaging/` | PyInstaller spec |

## Conventions

- No import-time side effects; heavy libraries (faster-whisper, model2vec,
  onnxruntime, sounddevice, pynput) are imported inside the functions that
  need them, which keeps startup around one second.
- User-facing errors are `ThroughlineError` subclasses carrying a `fix`.
- Logging only (rotating file in the platform log folder); `print` is banned by lint.
