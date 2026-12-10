# Design critique: the UI before the redesign

Screenshots of every screen and state are in [`before/`](before/), in light and dark where
the screen follows the system theme. They were captured from the real widgets with
demo data (the script lives outside the repo; the redesigned version is
`scripts/capture_screens.py`).

The short version: the app works, but every screen is a vertical stack of default Qt
widgets on a beige background. Nothing tells the eye where to look first, and the most
important screen, the overlay, has a bug that makes its main text the smallest thing on it.

## Problems that run through every screen

| Area | What's wrong |
|---|---|
| **Hierarchy** | Each page is one column of same-weight blocks: title, paragraph, card, buttons. There's no primary focal point, and secondary actions (Back, Settings, Export) look the same as primary ones apart from colour. |
| **Type** | Whatever system font Qt picks (Helvetica on macOS, Segoe UI on Windows), in four sizes with no tracking or line-height control. Headings are large but not crafted; numbers are proportional, so stats jiggle as they change. |
| **Spacing** | Page margins are 32 px everywhere, but inside cards the rhythm drifts (16, 12, 24, 8). Buttons are 44 px tall, chunky for a desktop app, and controls inside cards float at random heights. |
| **Colour** | One beige background, white cards, one teal. No elevation; cards are separated from the page only by a 1 px border. Dark mode is the same layout with inverted colours, so it reads flat and muddy. |
| **Default widgets** | `QTreeWidget` with header and checkboxes for the script, `QListWidget` for history, a `QTabWidget` for settings, the native combo box arrow, unstyled checkboxes, `QTextBrowser` for the report. They give away "Qt prototype" at a glance. |
| **Icons** | None, apart from Unicode triangles (◀ ▶) and a bullet (●) in the privacy badge. |
| **Motion** | None. Pages swap instantly, and the overlay's text replaces itself with no transition. |
| **States** | No empty-state design (just one sentence), no skeletons, and errors are plain caption text or a native `QMessageBox`. |
| **Keyboard** | No command palette, no visible shortcut hints, and focus rings are a 2 px border that resizes the button (the layout shifts on focus). |
| **Copy** | Mostly clear, but long. Several screens explain themselves in a paragraph instead of letting the layout do it ("Tick “must say” on points you can't afford to skip: they always alert…"). |

## Screen by screen

### Onboarding (`onboarding-*`)
- Five bare pages with a title, a paragraph and two buttons. No step indicator, so you
  can't tell how long setup is.
- The mic check is a grey 14 px bar. It works, but it isn't something people would look
  at and trust; there's no sense of "it can hear me".
- The model download is a generic `QProgressBar` with a status string.
- The finish ("You're ready") is the same as every other page: no moment of arrival.
- Lots of empty space below the content because everything is top-aligned.

### Home (`home-empty-*`, `home-history-*`)
- The app name in 28 pt bold is the biggest thing on the screen, but it carries no
  information. The real primary action, opening a deck, is one of two equal buttons.
- Recent sessions are a plain list of strings
  (`2026-12-08 20:40 · Why cities need more trees · 82% covered · 143 wpm`); the list box
  has a fixed height, so three items leave a large empty white box.
- The Rehearsal/Live choice looks like two unrelated buttons, not a segmented control.
- The privacy badge is a rectangle with a text bullet; "Settings" and "Send feedback" are
  bare links floating at the bottom.

### Script review (`script-review-*`)
- A `QTreeWidget` with columns "Must say · Point" and "Importance". The importance column
  repeats "Key/Normal/Minor" as plain words; long points are cut off with "…".
- No sense of slides: the deck is a tree, not a sequence of slides with what you'll say on
  each. There are no thumbnails.
- The separate-script editor is a fixed 120 px text box with a long placeholder.
- "Use this script", "Back" and "Start" sit on one row with equal weight apart from colour.

### Getting ready / error (`loading-*`, `error-start-*`)
- A title, a sentence and an indeterminate progress bar at the top of an empty page.
- The error state reuses the same page with the message in caption text; it doesn't look
  like an error or point at the fix.

### Live control window (`live-control-*`)
- A card with a status sentence and a level bar, then four equal buttons with Unicode
  arrows, then a paragraph that lists hotkeys in pynput syntax (`<ctrl>+<alt>+<right>`).
- The bottom 60 % of the window is empty.

### Overlay (`overlay-*`)
- **Bug:** the current point, which should be the largest text, renders at body size,
  *smaller* than the "Next" line (see `overlay-live.png`). The app-wide stylesheet sets a
  font size on every `QWidget`, which overrides the size `FitLabel` computes. In compact
  mode the next line is also clipped.
- The status row ("● Listening · Slide 3 of 5 … 1 to revisit  Local only") is five pieces
  of grey text competing at the same size.
- Missed points are listed as bullets in the same grey as everything else.
- The background is an opaque near-black rectangle with a 1 px border: no translucency, no
  shadow, and a visible 14 px resize grip square in the corner.
- No progress indicator for where you are in the talk, and the listening dot is static.

### Report (`report-*`)
- A `QTextBrowser` showing HTML headings and bullet lists. "Pace over time" is a run-on
  line of numbers (`0:00: 128 0:30: 141 1:00: 152…`).
- No headline: the most important number (coverage) is bold text in a sentence.
- Coverage by slide is a three-column table with the numbers pushed to the far right.
- No charts at all.

### Settings (`settings-*`)
- A `QTabWidget` with native-looking tabs and a `QFormLayout`. Sliders have no value
  labels, so "Opacity" and "Text size" give no feedback; nothing previews the overlay.
- Long explanatory captions at the bottom of each tab instead of next to the setting they
  explain. No search.
- The hotkeys tab asks people to type pynput syntax (`<ctrl>+<alt>+o`) into text fields.

### Error dialogs (`error-dialog-*`)
- Native `QMessageBox` with a warning triangle: abrupt, and it looks different from the
  rest of the app.
