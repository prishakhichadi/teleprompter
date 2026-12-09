# Changelog

All notable changes to this project. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versioning: [SemVer](https://semver.org/).

## [Unreleased]

## [0.2.0] - unreleased

A rewrite of the prototype into an installable desktop app.

### Added
- PySide6 app: home, deck review with must-say marking, live session, report.
- Calm overlay: current/next point, amber "to revisit" count, ghost recovery
  card; drag, snap, resize, opacity, click-through, compact; remembers placement.
- First-run onboarding: mic check, model download with progress, voice calibration, sample deck.
- Imports for PDF, Word, Markdown and text scripts alongside PowerPoint (with notes).
- Slide sync with PowerPoint and Keynote; arrow/clicker key following; global hotkeys.
- Ghost presenter summaries: local by default; Ollama, OpenAI, Anthropic opt-in, keys in the OS keychain.
- Rehearsal reports: coverage per slide, missed must-say, pace over time,
  fillers, pauses, timeline, progress history; Markdown and PDF export.
- Rehearsal and Live modes; settings with a privacy indicator.
- Update check, consent-based crash reports, opt-in usage counts (no endpoint yet).
- Eval harness with six labelled talks, a CI regression gate, and an end-to-end audio eval.

### Changed
- Speech: faster-whisper with Silero VAD endpointing; worst measured
  phrase-to-overlay latency 1.09 s (was 4.4 s).
- Matching: model2vec static embeddings (no PyTorch) and a windowed tracker;
  alert precision on the labelled set ~94 % (was ~8 %).
- Startup to first window ~1 s (was 9–12 s).

### Removed
- Tkinter prototype and its scripts.
