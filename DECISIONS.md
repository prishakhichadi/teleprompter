# Decisions log

Decisions made during the overhaul, newest last. Larger ones have an ADR in
[docs/adr](docs/adr/README.md).

| # | Decision | Why | Alternatives |
|---|---|---|---|
| 1 | **Name: Throughline** | Says what the product protects (the thread of your talk), not what it is built from; easy to say and spell; works as a verb-free brand. Lives only in `src/throughline/branding.py` so a rename is one file plus the package name. | *Cuecard* (generic, many existing apps), *Waypoint* (navigation connotation, crowded name). Trademark search not done: owner to check before launch. |
| 2 | **Licence: MIT** | Maximises adoption and contributions for a free desktop tool; all dependencies are MIT/BSD/Apache or LGPL (PySide6, dynamically linked). | Apache-2.0 (patent grant, more boilerplate), GPL (limits reuse). |
| 3 | **UI: PySide6** | See ADR 0001. | Tkinter, PyQt6, Tauri/Electron. |
| 4 | **Speech: faster-whisper `base.en` int8 + Silero VAD** | See ADR 0002. Worst real-time latency 1.09 s. | tiny.en, small.en, Moonshine. |
| 5 | **Embeddings: model2vec `potion-base-32M`** | See ADR 0003. Best eval score, no PyTorch. | MiniLM, bge-small, potion-8M/retrieval. |
| 6 | **Tracker: windowed priors + confidence bands** | See ADR 0004. Alert precision ~8 % → ~94 %. | Global argmax (prototype). |
| 7 | **Python ≥ 3.10, uv, hatchling src layout** | 3.10 is the oldest version still receiving security fixes that all dependencies support; uv gives a lockfile and fast CI. | Poetry, pip-tools. |
| 8 | **Missed points shown as a calm amber count, never red or flashing** | Presenters glance at the overlay under stress; alarm colours raise anxiety and draw the audience's eye if the screen is shared. | Red badge, toast popups. |
| 9 | **Live mode alerts only Key and must-say points; Rehearsal shows everything** | Live needs calm; rehearsal needs complete feedback. | One mode with a slider. |
| 10 | **Ghost presenter defaults to a local extractive summary** | Instant, private, works offline. Ollama/OpenAI/Anthropic are opt-in; the overlay and home screen show "Cloud summary on" whenever text can leave the device. | Cloud by default. |
| 11 | **API keys in the OS keychain (`keyring`)** | Never stored in settings files or logs. | Encrypted settings file. |
| 12 | **Default cloud models: `gpt-4o-mini`, `claude-haiku-5-5`, Ollama `llama3.2:3b`** | Smallest/cheapest current model of each provider; recovery summaries are a few short lines. Editable in settings. | Larger models (slower, costlier). |
| 13 | **Auto-advance off by default, and it never presses keys** | Auto-advance only moves Throughline's own slide pointer; sending keystrokes to PowerPoint could skip a slide in front of an audience. | Synthetic key presses. |
| 14 | **Slide sync: AppleScript (macOS) / COM (Windows) probes first, key following second** | Probes are exact and need no Accessibility permission; key following covers other apps. Keys are ignored while a probe answers to avoid double counting. | Key following only. |
| 15 | **Update check on by default, toggleable** | Only fetches the latest release tag from the GitHub API; sends no user data. Unsigned builds have no auto-updater, so users need a nudge. | Off by default. |
| 16 | **Usage analytics off by default, local queue, no endpoint configured** | No service may be signed up for in this overhaul; the queue is allow-listed to event names and numbers so the owner can wire an endpoint later without changing what is collected. | Third-party SDK. |
| 17 | **Crash reports: local file, consent, user submits a pre-filled GitHub issue** | No crash service needed; the home folder is redacted; the user reviews every report. | Sentry (needs an account, sends automatically). |
| 18 | **Reports: Markdown + PDF via Qt's QPdfWriter** | No extra PDF dependency. | ReportLab, WeasyPrint. |
| 19 | **Session history as one JSON file per session, on device** | Simple, inspectable, easy to delete ("Keep history" toggle). | SQLite. |
| 20 | **Models downloaded on first run from Hugging Face, not bundled** | Keeps installers small and lets users pick model size; onboarding shows size and progress. | Bundled weights (~275 MB larger installers). |
| 21 | **Calibration shifts the match threshold by at most −0.15/+0.08** | Asymmetric so a poor reading makes tracking more forgiving but never much stricter. | No calibration. |
| 22 | **PyInstaller for installers** | Mature support for PySide6 and CTranslate2 native libraries on all three OSes; one spec file. | Briefcase (weaker native-library handling), Nuitka (slow builds). |
| 23 | **No video-call / screen-share / cloud-slides integrations** | Out of scope by brief; listed under Future in HANDOFF.md. | — |
| 24 | **Visual direction: "Stage light"** | Calm graphite surfaces, warm off-white text, teal for "following" and amber for "revisit". Dark and low-glare, so the overlay disappears into a dim room until you look at it. Keeps the existing brand colours. See [docs/design/DIRECTION.md](docs/design/DIRECTION.md). | "Editorial paper" (cream overlay glows on stage), "Instrument panel" (too tense and numeric for a confidence tool). |
| 25 | **Native title bars with a sidebar layout, not a custom frameless window** | Frameless windows lose OS behaviour (snapping, double-click to zoom, traffic-light placement, accessibility) and need per-OS code. PySide 6.12 offers no unified-toolbar hint, and vibrancy needs native code. The sidebar sits flush under the native bar, so the window still reads as one surface. | Frameless window with drawn controls; macOS unified toolbar via native code. |
| 26 | **Typographic slide thumbnails instead of rendered slides** | Rendering real slides needs PowerPoint or LibreOffice, which Throughline doesn't require. Each slide is drawn from its own title and text with a soft tint per deck, so the rail and home cards still show the shape of a talk. | Bundling LibreOffice (hundreds of MB); no thumbnails. |
| 27 | **Charts painted with QPainter from the design tokens** | No plotting dependency; the charts match the theme exactly in light and dark and use tabular figures. | QtCharts (not in PySide6 Essentials), matplotlib (large, looks foreign). |
| 28 | **Errors from opening files appear as toasts, not modal message boxes** | A file that can't be opened isn't an emergency; a toast explains what happened without blocking the window and offers the next step. Destructive confirmations still use an in-app dialog. | QMessageBox everywhere. |
| 29 | **Overlay opacity fades the card, not the text, and never below 70 %** | Fading the whole window also faded the words, which is the opposite of what a presenter needs from across a room. The opacity setting now maps to the card's background between 70 % and 100 % (first 50 %, raised after the 30 % setting proved hard to read on light slides), so text stays crisp and readable over any slide. | Window opacity (dims text); no floor (unreadable at 30 %). |
| 30 | **Missed points listed in a hover popup, not inline in the overlay** | An inline list changed the overlay's height whenever a point was missed, which made the card jump mid-talk. The amber pill keeps a fixed size and lists the points on hover; the full list is in the report. | Inline list in expanded mode. |
| 31 | **Settings on one scrolling page instead of tabs** | Search needs to show matches from every section at once, and one page makes the whole set of options easy to scan. The sidebar still jumps between sections. | Tabs with per-tab search. |
