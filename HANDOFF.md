# Handoff: the Throughline overhaul

Branch: **`overhaul`** (created from `main`, pushed regularly; `main` untouched).
Review the branch, then merge it yourself when you're happy.

## In one paragraph

The Tkinter prototype is now **Throughline**, an installable PySide6 desktop
app with a typed, tested core. Speech is transcribed locally with
faster-whisper and Silero VAD, then matched to the script with model2vec
embeddings and a windowed tracker. The window opens in about 1 s (was 9–12 s).
The worst measured delay from the end of a phrase to the overlay update is
1.09 s (was 4.4 s). Alert precision on the labelled set is about 94 % (was
about 8 %). The work includes onboarding, an overlay, slide sync, ghost
summaries, reports with history, packaging, CI and docs, and a full UI redesign
on a design system (see below). It has 227 tests;
core-logic coverage is 91 %.

## Phases

| Phase | Status | Highlights |
|---|---|---|
| 0 Audit and plan | Done | [PRODUCT_AUDIT.md](PRODUCT_AUDIT.md), [PLAN.md](PLAN.md), baseline measurements, STT and embedding benchmarks |
| 1 Foundation | Done | src layout, uv, ruff, mypy `--strict`, pytest, pre-commit, CI on 3 OSes; domain / services / adapters / UI layering; typed events; engine on worker threads; eval harness with a regression gate |
| 2 Core features | Done | Import .pptx (with notes), .pdf, .docx, .md, .txt; must-say marking; PowerPoint/Keynote sync, key following, hotkeys; ghost presenter (local + Ollama/OpenAI/Anthropic, keys in keychain); reports (coverage, must-say, WPM, fillers, pauses, timeline), Markdown/PDF export, history; rehearsal vs live |
| 3 UI | Done, then redesigned | Design tokens with contrast tests; calm overlay (drag, resize, snap, opacity, click-through, compact, persisted, reduced motion); home, review, preparing, live and report screens; settings with privacy indicator; onboarding (mic meter, model download, calibration, sample deck) |
| 4 Ship | Prepared, not published | macOS DMG and Windows installer, built and smoke-tested in CI on every push; draft-release workflow, update check, crash and usage consent; README, ARCHITECTURE, CONTRIBUTING, CHANGELOG, PRIVACY, MIT LICENSE, landing page, launch drafts |

## Screenshots

All taken from the real app (offscreen renderer on macOS). Every screen and
state, light and dark, is in [docs/design/after](docs/design/after/);
regenerate them with `QT_QPA_PLATFORM=offscreen uv run python scripts/capture_screens.py`.

## UI redesign: before and after

The second pass rebuilt the interface on a design system. After the first
real rehearsals it was restyled as "Frost" (blue-black ink or icy paper, lilac
for brand and controls, mint for live and good, amber for revisit, Inter Bold
headlines with monospaced annotation labels, Lucide icons); the earlier
"Stage light" (graphite, teal, a serif) is kept in the direction doc. The
audit is in [docs/design/CRITIQUE.md](docs/design/CRITIQUE.md),
the direction in [docs/design/DIRECTION.md](docs/design/DIRECTION.md), and
the full sets in [before](docs/design/before/) and [after](docs/design/after/).

| Before | After |
|---|---|
| ![Home before](docs/design/before/home-history-light.png) | ![Home after](docs/design/after/home-light.png) |
| ![Script before](docs/design/before/script-review-light.png) | ![Script after](docs/design/after/script-light.png) |
| ![Report before](docs/design/before/report-light.png) | ![Report after](docs/design/after/report-light.png) |
| ![Overlay before](docs/design/before/overlay-live.png) | ![Overlay after](docs/design/after/overlay-live-light.png) |
| ![Onboarding before](docs/design/before/onboarding-2-microphone-dark.png) | ![Onboarding after](docs/design/after/onboarding-2-microphone-dark.png) |

What changed:

- **Shell:** a sidebar with page transitions and a command palette (Cmd/Ctrl+K),
  plus shortcuts for open, start, settings and each page.
- **Home:** deck cards with a cover and last score, recent rehearsals, a
  first-run empty state.
- **Script:** a slide rail beside each slide's points; a star marks must-say.
- **Overlay:** a translucent card with a fixed layout that never jumps, a
  breathing listening dot, slide progress segments and an amber "to revisit"
  pill that lists missed points on hover. Small text is AA on the card.
- **Report:** a headline score that counts up, coverage per slide with jump to
  slide, pace and progress charts, filler words and tips.
- **Settings:** one searchable page with a sentence under every option and an
  overlay preview that updates instantly.
- **Onboarding:** a step indicator, sliding pages, a live mic visualizer and a
  check mark that draws itself in.
- **Throughout:** the OS reduced-motion setting turns off every animation;
  focus rings on every control; in-app dialogs and toasts replace system
  message boxes; one consistent, calm voice in the copy.

A fresh designer review of the after-shots found 15 issues. Most were fixed at
once and the rest later; see "UI follow-ups" below (decision 33).

## Evaluation and benchmarks

All on an Apple M1 (8 GB), CPU only. Details and alternatives are in the ADRs.

**Before → after**

| Metric | Prototype | Throughline |
|---|---|---|
| Time to first window | 8.8–11.7 s | 0.95–1.07 s |
| Phrase end → overlay (mean / worst) | 2.3 s / 4.4 s | 0.86 s p50 / 1.09 s max |
| Alerts on the recorded talks (prototype audit) | 18 for 3 real misses; 8 on a talk with none | not re-run on those recordings; see eval below |
| Alert precision (labelled set) | ~8 % | 0.94 (slide sync) / 0.94 (speech only) |
| Install footprint | ~1.2 GB venv (PyTorch) | 91 MB macOS DMG (245 MB installed) + ~275 MB models downloaded once |

**Text eval** (`uv run python eval/run_eval.py`; six talks, two held-out decks)

| Scenario | Position | Ad-lib stability | Precision | Recall | Coverage recall |
|---|---|---|---|---|---|
| With slide sync | 98.8 % | 1.00 | 0.94 | 0.94 | 0.95 |
| Speech only | 98.8 % | 1.00 | 0.94 | 1.00 | 0.95 |

**End-to-end audio eval** (`eval/run_audio_eval.py`, real models, synthetic speech from macOS `say`)

| Condition | Precision | Recall | Coverage | WER | Latency p50 / p95 / max |
|---|---|---|---|---|---|
| Clean, real time | 0.89 | 1.00 | 0.94 | 7.4 % | 0.86 / 1.00 / 1.09 s |
| 10 dB SNR noise | 0.84 | 1.00 | 0.93 | 12.4 % | – |
| 10 dB SNR, no hotwords | 0.80 | 1.00 | 0.93 | 13.1 % | – |

**After the UI redesign** (re-measured 2026-12-10, same machine):

| Metric | Before redesign | After redesign |
|---|---|---|
| Phrase end → position update (p50 / p95 / max) | 0.86 / 1.00 / 1.09 s | 0.85 / 0.90 / 0.97 s (idle run) |
| Overlay update and repaint (p50 / p95, 200 updates) | not measured | 3.3 / 6.1 ms |
| Time to first window (5 runs) | 0.95–1.07 s | 0.78–1.16 s |

The engine didn't change; the redesigned overlay adds a few milliseconds per
update. Three runs gave p50 0.85–0.87 s and p95 0.90–1.02 s every time, but
the worst single phrase varied: 1.29 s (CPU shared with test jobs), 2.20 s
and 0.97 s (both on an idle machine). In the 0.97 s run every talk's slowest
phrase was under 1 s, so the 2.2 s looks like an occasional OS scheduling
stall rather than a regression; it's worth watching in real rehearsals.
Precision, recall and WER matched the earlier run (0.89 / 1.00 / 7.4 %).

**Pick-up delay** (added after rehearsals; `eval/run_audio_eval.py --realtime`,
from the end of a sentence until the overlay shows its point; negative means it
showed before the sentence ended):

| Speech | Before | After unfinished-phrase tracking |
|---|---|---|
| Run-on (`--run-on`, 3 talks) | p50 3.33 s, p95 7.80 s, 69 % shown | p50 −0.80 s, p95 0.98 s, 84 % shown |
| With pauses (`--partials`, 3 talks, idle) | not measured | p50 −1.43 s, p95 0.61 s, 100 % shown |

Phrase-end latency with snapshots on, idle: p50 0.90 s, p95 1.16 s, max 1.70 s
(from 0.85 / 0.90 / 0.97 s), since snapshots share the CPU. A full 7-talk run
that overlapped other work had one 8.9 s phrase, so CPU contention still shows.
On run-on speech alert precision rose from 0.43 to 0.75 and transient alerts
fell from 11 to 0.

The synthetic voices are cleaner than real rooms, so expect real-world numbers
to be somewhat lower. Real recordings are the most valuable next addition.

## Decisions

- [DECISIONS.md](DECISIONS.md): 23 logged decisions, including the name
  (Throughline over Cuecard/Waypoint), MIT, default models, privacy defaults
  and PyInstaller.
- ADRs: [0001 PySide6](docs/adr/0001-desktop-ui-toolkit.md),
  [0002 speech](docs/adr/0002-speech-recognition.md),
  [0003 embeddings](docs/adr/0003-embedding-model.md),
  [0004 tracker](docs/adr/0004-position-tracker.md).
- The name lives in `src/throughline/branding.py`. A full rename also needs the
  package directory, `pyproject.toml` and the docs.

## Review pass

An independent review of the whole branch found 7 confirmed bugs and
several smaller ones. All the confirmed ones are fixed, each in its own
`fix:` commit with a test where one was practical:

- The session could hang on "Finishing…" after a mic failure, or when the
  work queue was full.
- Pressing Back while loading still started the session.
- Closing the window mid-talk lost the report.
- The overlay error dot stayed stuck after one hiccup.
- Overlay position was overwritten by stale settings.
- Typing keys and our own hotkeys stepped slides.
- Windows release builds crashed in the smoke test, and the retired
  `macos-13` runner was still in the workflow.
- Smaller fixes: the report's privacy footer, crash-report wording,
  microphone leaks in onboarding, and resize saving.

Still open (plausible, not confirmed):

- `SlideSync` polls `osascript` every 0.4 s. Each call can take up to 1.5 s
  when an app is busy, which delays slide sync but doesn't block the UI.
- Key following can't tell a running PowerPoint/Keynote slideshow from
  editing when the AppleScript/COM probe isn't answering. With the probe
  working, keys are ignored and the probe is used instead.

## Not tested (could not be tested here)

- **Windows and Linux at runtime.** CI runs the tests there; nothing was run
  on a real machine. PowerPoint COM sync (`slides/sync.py:PowerPointComProbe`)
  and the Windows reduced-motion check are untested.
- **Keynote/PowerPoint AppleScript sync and pynput key following** against
  the real apps. Both need macOS Automation/Accessibility permission prompts,
  which can't be granted headlessly.
- **A real microphone in a real room.** All audio evals use synthesized speech
  plus added noise. Calibration constants (`services/calibration.py`) are
  reasoned defaults, not fitted to recordings.
- **On-screen behaviour**: dragging, snapping and click-through on multiple
  monitors; transparency under Wayland; screen readers (VoiceOver, Narrator, NVDA).
- **Frozen builds** on Linux (the macOS DMG and the Windows installer are
  built and smoke-tested in CI). The release workflow has never run. Intel Macs aren't
  built, by choice (decision 44).
- **Cloud summary providers** against live APIs (no keys used). Request
  formats follow the public docs; the Anthropic default model id is
  `claude-haiku-5-5`.
- Startup time on low-end Windows laptops, where the 5 s target has the least headroom.

## Rehearsal findings

A real three-minute rehearsal of a three-slide PDF lecture deck (bullets,
no speaker notes) on macOS turned up five problems, now fixed:

- Starting a session crashed the app on macOS (pynput read the keyboard
  layout off the main thread). Decision 34.
- Arriving part-way down a slide reported every point above as missed.
- Without the Accessibility permission, hotkeys silently did nothing; the Live
  page now says where to turn it on.
- PDF arrow bullets ("➢") leaked into the deck title and missed points.
- One- and two-word headings counted as key points.

A second round, from the owner's rehearsal notes and screenshot:

- The recovery summary drew over the "Heard" line in the overlay. Rows now give
  way in priority order (decision 37); a test checks three sizes for overlap.
- Opening a slide by reading its title jumped to the slide's last line. Titles
  are now tracked at the top of each slide (decision 35).
- The overlay trailed long run-on speech by seconds. Unfinished phrases now
  drive tracking (decision 36).
- The interface looked generic; it was restyled (decision 38).

A third round closed the accuracy items left from the rehearsal:

- PDF slide titles are now the text set in the largest type, since slide apps
  often store the title last (decision 39). All three rehearsal slides
  imported with a bullet as their title before.
- Outline headings of up to four words ("Images of the shadow") are labels,
  not key points, when lines are nested under them (decision 40).
- The embedding model loads while the session prepares, not on the first
  phrase, which used to wait 0.8–1.4 s for it (decision 41).

Still open: tuning on real recordings. Every threshold is still fitted to
synthesized speech; see "Next 5 things".

## UI follow-ups

The five items the design review left for later are done: the settings preview
draws the real overlay, report cards keep their own heights, the Live page has
the standard header, the command palette keeps the selection and its heading in
view, and onboarding's footer buttons line up with the content edge. Fixing
them turned up two more, also fixed: the report's summary card cut off its
second row of stats in a narrow window, and page headers squeezed their titles
beside their buttons.

The session controller and onboarding now have flow tests with fakes for
models, audio, slides and keys (coverage 81 % and 90 %, from 23 % and 66 %).

## Windows app

`bash scripts/build_windows_installer.sh` (Git Bash, after the PyInstaller
build) makes `dist/Throughline-Windows-Setup.exe` with Inno Setup, and
`bash scripts/smoke_windows_installer.sh` installs it silently, runs the
installed copy, uninstalls it and checks nothing is left. CI's "Windows
installer" job does all of it on every push and keeps the installer on the run
for 14 days (Actions → the run → Artifacts), so you can try a build on a
Windows PC before any release. It installs per user with no admin prompt
(decision 46). The release workflow ships it under a fixed name, which the
site's Windows button links to.

Going through Windows found and fixed:

- PowerPoint slide sync almost certainly never worked: the polling thread
  never initialised COM, the slideshow lookup only worked with wrapper modules a
  frozen app can't generate, and a PowerPoint that quit mid-talk raised an
  error that escaped the probe. Now tested against a stand-in for comtypes.
- Any error from a slide probe ended slide sync for the rest of the talk; it
  now logs and keeps polling.
- A second launch started a second copy that also took the microphone; it now
  brings the first forward (decision 47). Applies on every OS.
- The window didn't carry the Start menu shortcut's taskbar identity, so it
  wouldn't group under a pinned icon.

Not yet tried on a real Windows PC: PowerPoint sync against a live slideshow,
the microphone, the overlay over a full-screen slideshow, and hotkeys. CI
installs and launches the app but has no PowerPoint, mic or display.

## Installable macOS app

`uv run --group package pyinstaller packaging/throughline.spec --noconfirm`
builds `dist/Throughline.app`; `bash scripts/build_dmg.sh` wraps it in a DMG and
`bash scripts/smoke_app.sh dist/Throughline.app/Contents/MacOS/Throughline`
checks it. CI's "macOS app" job does all three on every push and keeps the DMG
on the run for 14 days (Actions → the run → Artifacts). Nothing is published.

Building it for real found three crashes that tests from a source checkout
couldn't: the fonts failed to load inside the bundle, a speech library relaunched
the app as a helper process, and the self-test never opened a window. All are
fixed, and the smoke test now opens one. The app is unsigned, so Gatekeeper asks
the user to approve it once (docs/install-unsigned.md). Tested on macOS 15 arm64;
Intel Macs aren't built (decision 44). The app requires macOS 14.4, which the
bundled Qt is built for (it claimed 11 and would have failed to launch there).

Slide sync on macOS asks Keynote or PowerPoint directly instead of going
through System Events, so it needs one Automation permission per app rather
than two, skips an app that isn't installed, and tells the presenter on the
Live page if they turned the permission down. It is tested against fakes and
the scripts compile against PowerPoint's dictionary; a live slideshow test is
still to do (Keynote isn't installed on the development Mac).

`Throughline --download-models` fetches the models without the app; from the
packaged app against an empty data folder it downloaded both (about 290 MB) in
under 20 seconds. Use it to prepare a computer that will be offline.

The Mac app has a native menu bar (About, Settings ⌘,, File, Session, Go,
Window, Help) driven by the palette's commands, and the logo is exported as SVG
for the README and the site.


## Owner to-do

Prepared but deliberately not done, per the brief:

1. **Review and merge** `overhaul` into `main`.
2. **Releases**: push a tag (`git tag v0.2.0 && git push origin v0.2.0`) to run
   `.github/workflows/release.yml` (actions bumped to the same generation as CI;
   it has never run, so watch the first one). It attaches the installers to a
   draft release; check the assets, then publish. The site's Mac buttons link
   to `releases/latest/download/Throughline-macOS-arm64.dmg`, so that asset name
   must stay as it is.
3. **Code signing** (optional, removes OS warnings): see
   [docs/install-unsigned.md](docs/install-unsigned.md). You'll need an Apple
   Developer ID ($99/yr) and a Windows Authenticode certificate.
4. **GitHub Pages**: Settings → Pages → Source: **GitHub Actions**. Branch deploys
   only serve the root or `/docs`, so `.github/workflows/pages.yml` publishes
   `site/` on every push to `main` that touches it (or run it by hand).
5. **Issue templates / labels**: the feedback link opens `issues/new/choose`.
   Add templates (and a `crash` label for crash reports) if you want structured reports.
6. **Analytics endpoint** (optional): `services/telemetry.py` queues opt-in
   events locally; set `ENDPOINT` and add a sender if you choose a service.
7. **Trademark check** on "Throughline" before launch.
8. **Record a GIF** of a real rehearsal for the README (placeholder comment in README).
9. **Launch posts**: drafts in [docs/launch](docs/launch/). Post when releases exist.
10. **Test on Windows** before the first release that includes it: download
    the installer from the latest CI run (Actions → CI → Artifacts →
    Throughline-Windows-Setup), install it, rehearse with the mic, and start a
    PowerPoint slideshow to check the overlay follows it. If Windows isn't
    ready by release day, delete its file from the draft release; the site's
    Windows button then has nothing to download, so also hide it (the
    `for-win` links in `site/index.html`). On macOS, test with Keynote.
11. Review [PRIVACY.md](PRIVACY.md); it's a draft written for this app, not legal advice.

The two older copies of the repo (`~/Desktop/teleprompter`,
`~/Desktop/projects/teleprompter`) were left alone because they contain
uncommitted work. Delete them yourself once you've checked them.

## Future (out of scope for this overhaul)

- Zoom, Google Meet, Microsoft Teams and OBS integrations; hiding the overlay
  from screen capture.
- Google Slides, Canva and Teams Live slide sync.
- Speaker diarisation for panels and Q&A tracking.
- On-device LLM summaries bundled (rather than via Ollama).
- Mobile companion as a remote or clicker.

## Next 5 things

1. **Collect 10–20 real rehearsal recordings** (with consent), label them,
   and add them to the eval. Refit calibration and thresholds on real data.
2. **Run on a real Windows PC** with PowerPoint; fix whatever slide sync, the overlay and hotkeys turn up.
3. **Ship v0.2.0** through the release workflow; sign the macOS build if possible.
4. **Main window flow tests**: with the controller and onboarding covered,
   `ui/main_window.py` is the largest module tested mostly through screenshots.
5. **A "practise the slides you missed" rehearsal mode**, started from the
   report's points to revisit (the report already charts pace and coverage).
