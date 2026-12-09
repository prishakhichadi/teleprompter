# Plan

Living document. The checklist at the bottom is the source of truth for
resuming work.

## Product

**Throughline** — a privacy-first presentation co-pilot. It listens locally,
follows the presenter through their script even when they paraphrase, and
quietly shows where they are, what comes next and which key points they have
skipped. The name lives in one place: `src/throughline/branding.py`
(see DECISIONS.md for alternatives considered).

## Architecture decision

```
ui (PySide6)  ──subscribes──▶  EventBus  ◀──emits──  SessionEngine (worker threads)
                                                         │ depends on Protocols only
     composition root (app.py) wires concrete adapters ──┤
                                                         ▼
 adapters: audio.MicrophoneSource · audio.SileroVad · stt.FasterWhisperRecognizer
           matching.Model2VecEmbedder · slides.PptxDeckLoader · sync.* · summary.*
                                                         ▼
 domain (pure, no I/O): Deck/Point model · segmentation · importance ·
                        PositionTracker · analytics · extractive summary
```

- **Layering**: `domain` → `services` (engine, session recorder) → adapters
  → `ui`. Domain imports numpy at most. Models load lazily and explicitly.
- **Concurrency**: audio callback thread → bounded queue → STT worker →
  matcher (same worker; matching is ~1 ms) → events. UI receives events via a
  Qt signal bridge (queued connection), so the UI thread never blocks.
- **Interfaces**: `SpeechRecognizer`, `VoiceActivityDetector`, `Embedder`,
  `Summarizer`, `DeckLoader`, `SlidePositionProbe`. Each has one production
  implementation plus a deterministic fake used in tests and the eval.
- **UI**: PySide6 (ADR 0001). **STT**: faster-whisper int8 + Silero VAD
  endpointing (ADR 0002). **Embeddings**: chosen by the eval harness
  (ADR 0003). **Matching**: windowed tracker (ADR 0004).

## Features, by impact ÷ effort

| Priority | Feature | Impact | Effort |
|---|---|---|---|
| P0 | App starts; window < 5 s; models load in background with progress | Critical | S |
| P0 | Streaming STT with VAD (< 1.5 s phrase → overlay) | Critical | M |
| P0 | Accurate matcher: segmentation, notes + bullets, windowed tracker, few false alarms | Critical | M |
| P0 | Eval harness with precision/recall + position accuracy | Critical (guards everything) | M |
| P0 | Calm overlay: current point, next point, quiet missed badge | Critical | M |
| P1 | .pptx import with speaker notes; pasted / .txt / .md / .docx scripts | High | S |
| P1 | Slide sync: PowerPoint/Keynote probes on macOS, key-follow fallback, hotkeys | High | M |
| P1 | Post-talk report: coverage, missed must-say, WPM, fillers, pauses, timeline; Markdown + PDF; history | High | M |
| P1 | Ghost presenter recovery summary (local extractive) | High | S |
| P1 | Onboarding: mic check + level meter, model download progress, calibration, sample deck | High | M |
| P1 | Settings (validated, versioned, migrated); privacy indicator | High | M |
| P2 | Script editor with slide ↔ script mapping and must-say marking | Medium | M |
| P2 | Rehearsal vs live mode | Medium | S |
| P2 | Overlay placement: drag, resize, opacity, snap, monitor, click-through, compact | Medium | M |
| P2 | Optional summary providers (Ollama, OpenAI, Anthropic) with keychain keys | Medium | S |
| P2 | Auto-advance on next-slide content (off by default) | Medium | S |
| P3 | PDF slides import | Low | S |
| P3 | Packaging (PyInstaller) + CI release workflow + update check | High for launch | M |
| P3 | README, ARCHITECTURE, CONTRIBUTING, CHANGELOG, site, launch kit, privacy policy | High for launch | M |
| P3 | Opt-in analytics / crash reports (consent-gated, no backend yet) | Low | S |

## Progress checklist

### Phase 0 — understand
- [x] Fix the syntax error so the legacy app starts
- [x] Sample deck + three labelled talk fixtures + audio synthesis script
- [x] Baseline measurements (startup, latency, accuracy, RAM)
- [x] PRODUCT_AUDIT.md, PLAN.md
- [x] STT and embedding candidate benchmarks

### Phase 1 — foundation
- [ ] pyproject (uv, hatchling, src layout), ruff, mypy strict, pytest, pre-commit, CI matrix
- [ ] domain: model, segmentation, importance, events
- [ ] domain: windowed position tracker
- [ ] matching: embedder protocol, model2vec/fastembed adapters, disk cache
- [ ] eval harness (text mode + audio mode) and baseline scores
- [ ] audio capture, Silero VAD endpointer, faster-whisper recognizer
- [ ] session engine + event bus; composition root; logging; error hierarchy
- [ ] delete legacy modules
- [ ] ADRs 0001–0004

### Phase 2 — core features
- [ ] deck loaders: pptx (text + notes), txt/md, docx, pdf
- [ ] slide sync probes + key follower + hotkeys
- [ ] ghost recovery summary (extractive; optional providers)
- [ ] analytics + report (Markdown, PDF) + session history
- [ ] rehearsal vs live mode

### Phase 3 — UI
- [ ] design tokens + components
- [ ] overlay (compact/expanded, drag/resize/snap/opacity/click-through, persisted)
- [ ] main window: home, deck import, script editor, settings, report view
- [ ] onboarding flow
- [ ] every state designed; accessibility pass

### Phase 4 — ship
- [ ] PyInstaller specs + release workflow + update check
- [ ] README, ARCHITECTURE, CONTRIBUTING, CHANGELOG, PRIVACY, LICENSE
- [ ] /site landing page
- [ ] docs/launch drafts
- [ ] HANDOFF.md
