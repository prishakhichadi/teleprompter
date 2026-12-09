# 0001. PySide6 for the desktop UI

- Status: Accepted
- Date: 2026-12-10

## Context

The prototype used Tkinter. Its overlay could not be made translucent or
click-through reliably across platforms, had no high-DPI scaling on Windows,
no accessibility tree, and the styling looked dated. The core must stay in
Python (speech, matching and tracking are Python), Windows and macOS are
first-class, and the overlay has to be frameless, always on top, translucent,
draggable, and optionally transparent to mouse input.

## Options

| Option | Overlay (translucent, click-through, on top) | Accessibility | Packaging size | Notes |
|---|---|---|---|---|
| Tkinter | Partial; click-through needs per-OS hacks | Minimal | Smallest | Status quo, dated look |
| **PySide6 (Qt 6)** | Yes, built-in window flags | Native a11y tree on all OSes | ~350 MB installed (`PySide6-Essentials`); frozen size not yet measured | LGPL, official Qt binding |
| PyQt6 | Same as PySide6 | Same | Same | GPL unless commercial licence |
| Tauri / Electron + Python sidecar | Yes | Good | Electron large; Tauri small | Two runtimes, IPC, two toolchains |
| Flet / Flutter | Limited window control | Fair | Medium | Overlay flags not exposed |

## Decision

Use **PySide6-Essentials**. It gives every overlay requirement as a window flag
(`FramelessWindowHint`, `WindowStaysOnTopHint`, `WindowTransparentForInput`,
`WA_TranslucentBackground`), native accessibility names, high-DPI scaling,
dark-mode detection and a PDF writer (used for report export) in one LGPL
dependency, with no second runtime.

The engine never imports Qt. Engine events reach the UI through
`ui/bridge.py`, which re-emits them on the Qt thread with a queued
connection, so the UI could be replaced without touching the core.

## Consequences

- Install size grows (~350 MB unpacked); acceptable for a desktop app and
  far smaller than the PyTorch footprint the prototype carried.
- Startup measured at **0.95–1.07 s** to first window (target < 5 s), because
  speech and embedding models are imported only when a session is prepared.
- Widget tests run headless with `QT_QPA_PLATFORM=offscreen` and pytest-qt.
