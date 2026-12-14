# 0004. Windowed position tracker with confidence bands

- Status: Accepted
- Date: 2026-12-10

## Context

The prototype matched each phrase against the whole deck and alerted on any
point it had not seen. On recorded talks it raised **18 alerts for 3 real
misses** (~8 % precision) and **8 alerts on a talk with no misses**. Presenters
learn to ignore an assistant that cries wolf.

## Decision

`domain/tracker.py` keeps a position and scores candidates with:

- **Position priors**: small penalties for jumping backwards or across slides
  (0.03 next, 0.06 previous, 0.06 per slide, capped at 0.2) so a stray phrase
  can't teleport the cursor.
- **Three confidence bands**: on script (≥ match threshold), low confidence,
  off script (< 0.23). Only on-script phrases move the cursor.
- **Adaptive noise floor**: the 90th percentile of the last 20 non-matching
  scores plus a 0.12 margin raises the threshold for speakers whose ad-libs
  score high.
- **Missed-point grace**: a point counts as missed only once the speaker is
  at least one point past it, and is announced only at or above the alert
  tier (Normal in rehearsal, Key/must-say in live).
- **Recovery**: saying a missed point later emits `PointRecovered` and clears
  it from the overlay.
- **Slide sync** from the presentation app overrides speech when available.

Thresholds come from `TrackerConfig`; Settings shift them by sensitivity
(−0.05 / 0 / +0.07) and by the onboarding calibration (±0.15).

## Results (text eval, six talks)

| Scenario | Position | Ad-lib stability | Alert precision | Alert recall | Coverage recall |
|---|---|---|---|---|---|
| With slide sync | 98.8 % | 1.00 | 0.94 | 0.94 | 0.95 |
| Speech only | 98.8 % | 1.00 | 0.94 | 1.00 | 0.95 |

`eval/run_eval.py --check` fails CI if any metric drops below
`eval/baseline.json`.

## Consequences

- Precision went from ~8 % to ~94 % on the labelled set.
- The tracker is pure Python with no I/O, so it is fully unit-tested and the
  eval runs in seconds without models.
