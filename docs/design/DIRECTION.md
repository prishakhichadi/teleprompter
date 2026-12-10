# Visual direction

**Product personality:** calm, confident, quietly smart. Throughline is the thing that
keeps you composed on stage, so the UI should lower your heart rate, not raise it. That
rules out loud gradients, playful illustration, alarm colours and anything that moves
without a reason.

Three directions were explored. Each has a specimen with its palette, type and a sample
overlay in [`directions/`](directions/).

---

## A · Stage light *(chosen)*

![Stage light specimen](directions/a-stage-light.png)

**Mood:** a quiet theatre just before the lights go up. Deep graphite surfaces, warm
off-white text, one sea-glass teal that means "I'm with you", and a soft amber that means
"worth a look", never red. Light mode is the same idea in daylight: a warm, bright neutral
with ink text and the same two signals.

- **Palette:** graphite neutrals with a hint of warmth (`#0E0F11` → `#26282D`), warm
  off-white text (`#EDEDEC`), sea-glass teal accent (`#5CCFB9` dark / `#0D7A68` light),
  amber attention (`#F0B45C` / `#9A5B00`), muted green success, dusty rose only for
  destructive actions.
- **Type:** *Instrument Serif* for display moments (page titles, the report's headline
  score, the onboarding finish) paired with *Inter* for everything you read or click.
  The serif gives the app a human, editorial voice that no default Qt app or generic
  SaaS dashboard has; Inter keeps the interface crisp and has tabular figures for stats.
- **Overlay:** a smoked-glass card (dark, ~92 % opaque, 20 px radius, soft shadow, hairline
  white border at 8 %). Current point in Inter SemiBold, as large as fits; the next point
  in a quieter grey; a breathing dot for listening; thin segmented progress across the
  bottom; missed points as a small amber pill.

## B · Editorial paper

![Editorial paper specimen](directions/b-editorial-paper.png)

**Mood:** a well-set page. Cream paper, ink text, terracotta accent, serif everywhere.
Beautiful for the script editor and the report.

**Why not:** the overlay has to sit on top of slides in dim rooms. A bright cream card
glows on a projector-lit stage and pulls the audience's eye, and a condensed serif at
glance distance is harder to read than a sturdy sans. A serif interface also makes dense
settings screens feel slow.

## C · Instrument panel

![Instrument panel specimen](directions/c-instrument-panel.png)

**Mood:** a cockpit. Near-black surfaces, monospace numerics, lime signal accent,
hairline borders, every metric visible.

**Why not:** precise but tense. A presenter under stress doesn't need more numbers in
their peripheral vision; lime on black reads as "system alert". It suits a developer
tool more than a confidence tool.

---

## Why A

1. **Glanceable on stage.** Dark, translucent and low-glare: the overlay disappears into
   a dark room until you look at it, and the current point is the brightest thing on it.
2. **Calm signals.** Two meaningful colours only (teal = following, amber = revisit), so
   the overlay can be read by colour alone from a metre away.
3. **Distinctive without being loud.** The serif/sans pairing gives Throughline a voice in
   screenshots, and the restraint keeps it from looking like an "AI app".
4. **Continuity.** Teal and amber were already the brand colours on the site and README,
   so the redesign refines rather than replaces them.

The tokens that implement this direction live in `src/throughline/ui/tokens.py`.
