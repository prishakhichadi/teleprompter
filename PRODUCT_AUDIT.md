# Product audit — legacy prototype (commit `2b53f30`)

Audited on 2026-12-10 on an Apple M1 / 8 GB laptop, Python 3.11, using the
bundled sample deck (`src/throughline/resources/sample_deck.pptx`) and three
synthesized talks (`eval/fixtures/talks/*.json`, rendered with
`scripts/synthesize_talks.py`). Measurement scripts were run against the
original modules unchanged, apart from the one-character syntax fix.

## TL;DR

The core idea works: paraphrase-aware matching of live speech against a
script is genuinely useful, and Whisper + MiniLM are good enough to recognise
most paraphrased sentences. Everything around that idea is not yet a product:
the app did not start, it freezes for 9–12 s before showing anything, the
overlay is 1–4 s behind the speaker, and "missed point" alerts are mostly
false alarms (18 alerts for 3 real misses in one talk, 8 for 0 in another).

## What works

- Whisper `base` transcribes the synthetic talks accurately (WER ≈ 6 % on
  clean audio when given whole phrases).
- MiniLM similarity picks the right script sentence for 40 of 41 labelled
  paraphrased utterances when it is asked the right question (see the
  embedding benchmark in `docs/adr/0003-embedding-model.md`).
- Reading slide text from `.pptx` with python-pptx works.
- The overlay concept (current point plus a list of missed points) is the
  right shape for the product.

## What is broken

| # | Problem | Evidence |
|---|---------|----------|
| B1 | App does not start: stray `-` after the slide loop made `ffmain.py` a `SyntaxError`. | Fixed first, in `fix: remove stray character…`. |
| B2 | Duplicate "missed" alerts. `finalize_slide` re-fires every point already reported live, and leaving and re-entering a slide fires again. | "Good morning everyone" alerted twice; slide 5 points twice in the paraphrased run. |
| B3 | Slide text is one giant "sentence". `extract_sentences_from_text` splits on `.!?`, but bullets are separated by newlines, so the whole slide (title + all bullets) becomes one point, which is then always "missed". | 5 of 18 alerts in the paraphrased run, all 5 slides in the near-verbatim run. |
| B4 | `intrinsic_weight()` checks the substring `"is"`, which matches "this", "his", "list"… so weighting is close to random. | 6 of 17 script sentences get weight 1.0 purely by substring accident. |
| B5 | `_transcribe_audio_np` is defined twice; the second definition logs non-English but never filters it. | `ffstt.py` lines 36–56. |
| B6 | Speech is cut blindly every 3 s, so words are split across chunks and mis-heard. | "street trees" transcribed as "Street Freeze" at a chunk boundary. |
| B7 | The tracker is forward-only per slide: going back is ignored, and a late paraphrase of an earlier point can never clear its alert. | Out-of-order point in `paraphrased_with_skips` stays "missed". |
| B8 | The UI drops updates: `stt_callback` discards any result within 0.4 s of the previous one. | `ffmain.py` `_last_ui_update`. |
| B9 | Overlay bugs: "Next ▶" button is created twice; `set_tracker` is never called, so pressing Prev/Next raises `AttributeError: tracker`. Bare `except:` clauses hide errors. | `ffoverlay_tk.py` lines 190–206, 216, 325–337. |
| B10 | Pasted script blocks are mapped to slides by order only; one extra blank line shifts every following slide. | `split_script_by_slide`. |
| B11 | Speaker notes, VAD and adaptive thresholds are claimed in the README but do not exist. | README vs code. |
| B12 | "Review" ends the app: its Exit button destroys the root window. | `ffghost_summary_window.py`. |

## What is slow

| Metric | Legacy | Notes |
|---|---|---|
| Time before the first window can appear | **8.8–11.7 s** | Whisper loads at import time in `ffstt.py`; nothing is shown meanwhile. |
| Additional freeze after picking the deck | ~1–3 s (warm), 10+ s cold | MiniLM loads on the UI thread. |
| Speech → overlay latency, mean | **≈ 2.3 s** | Avg. 1.5 s waiting for the 3 s chunk to finish + 0.70 s transcription + UI poll. |
| Speech → overlay latency, worst case | **≈ 4.4 s** | Full 3 s chunk + 1.25 s transcription. |
| Peak memory | ≈ 2.0 GB footprint / 757 MB RSS | PyTorch + openai-whisper + sentence-transformers. |
| Install size | ≈ 1.2 GB venv | Mostly PyTorch. |

## Missed-point accuracy (legacy)

| Talk | Real misses | Alerts raised | Correct alerts |
|---|---|---|---|
| paraphrased_with_skips | 3 | 18 | 2 |
| near_verbatim | 0 | 8 | 0 |

Precision ≈ 8 %. A presenter would learn to ignore the overlay within a
minute, which defeats the product.

## What is embarrassing

- It does not start (B1), and when fixed it shows nothing for ~10 s.
- The overlay is labelled "AI Assistant" and opens at 980 × 620 px over the
  middle of the slides, with a red "Missed Content" list that fills up with
  false alarms mid-talk.
- No way to quit except Escape; no settings; no indication of whether the mic
  works.
- README advertises features that do not exist (B11).
- `main.py` prints "Hello from woc-main!"; project name is `promptvf`;
  pinned to Python `==3.10.9`; `ff` file prefixes carry no meaning; two
  modules (`ffparagraph_tracker.py`, `ffsemantic_matcher.py`) are dead code
  but still loaded (the former is imported by `ffmain.py`).
- `print()` instead of logging; no tests; no packaging.

## Couldn't verify in this environment

- The Tk UI itself was not driven interactively (the run was unattended);
  the startup path was timed by importing the same modules `ffmain.py`
  imports before its first window.
- Real-microphone behaviour (noise, distance, accents). Synthesized speech
  is cleaner than a real room; we added a 10 dB SNR noise variant to the STT
  benchmark to compensate.
