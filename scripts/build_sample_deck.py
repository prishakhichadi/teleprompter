"""Build the bundled sample deck used by onboarding, tests and the eval harness.

Run from the repo root::

    uv run python scripts/build_sample_deck.py

The deck is committed (it is ~35 KB), so this only needs re-running when the
content below changes. Speaker notes are the "script"; bullets are slide text.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

from pptx import Presentation
from pptx.util import Pt

OUTPUT = Path(__file__).resolve().parents[1] / "src/throughline/resources/sample_deck.pptx"

TITLE_LAYOUT = 0
CONTENT_LAYOUT = 1


@dataclass(frozen=True)
class SlideSpec:
    title: str
    bullets: tuple[str, ...]
    notes: str


SLIDES: tuple[SlideSpec, ...] = (
    SlideSpec(
        title="Cooler Cities with Street Trees",
        bullets=("A five-minute case for the cheapest climate fix we have",),
        notes=(
            "Good morning everyone. Today I want to convince you that planting street "
            "trees is the cheapest way to cool our cities. I will cover the problem, the "
            "evidence, the costs, and what we can do this year."
        ),
    ),
    SlideSpec(
        title="The urban heat island",
        bullets=(
            "Cities run up to 7°C hotter than nearby countryside",
            "Asphalt and concrete store heat and release it at night",
            "Heat waves kill more people than any other weather event",
        ),
        notes=(
            "Cities are measurably hotter than the countryside around them, sometimes by "
            "seven degrees. Dark surfaces like asphalt soak up sunlight all day and release "
            "it at night, so neighborhoods never cool down. This matters because heat waves "
            "are the deadliest kind of extreme weather."
        ),
    ),
    SlideSpec(
        title="What trees actually do",
        bullets=(
            "Shade cuts surface temperatures by 10–25°C",
            "Evapotranspiration cools the surrounding air",
            "A 10% increase in canopy lowers peak temperatures",
        ),
        notes=(
            "Shade is the obvious benefit. A shaded sidewalk can be twenty degrees cooler "
            "than one in full sun. Trees also release water vapour through their leaves, "
            "which cools the air around them like a natural air conditioner. Studies show "
            "that adding ten percent more canopy measurably lowers the hottest temperatures "
            "of the day."
        ),
    ),
    SlideSpec(
        title="Costs and benefits",
        bullets=(
            "A street tree costs about $300 to plant",
            "Every dollar returns about $2 in energy savings and health",
            "Maintenance is the hidden cost",
        ),
        notes=(
            "Planting one street tree costs roughly three hundred dollars. Over its life, "
            "every dollar spent comes back about twofold through lower energy bills and "
            "better health. The catch is maintenance: young trees need watering for their "
            "first three years, and that is where most programs fail."
        ),
    ),
    SlideSpec(
        title="What we can do this year",
        bullets=(
            "Map the hottest blocks first",
            "Partner with residents to water young trees",
            "Fund 500 trees from the parks budget",
        ),
        notes=(
            "First, we should map the hottest blocks and plant there first. Second, we can "
            "recruit residents to adopt and water young trees. Finally, I am asking the "
            "council to fund five hundred trees from this year's parks budget. Thank you."
        ),
    ),
)


def build(output: Path) -> None:
    prs = Presentation()
    for index, spec in enumerate(SLIDES):
        layout = prs.slide_layouts[TITLE_LAYOUT if index == 0 else CONTENT_LAYOUT]
        slide = prs.slides.add_slide(layout)
        slide.shapes.title.text = spec.title
        body = slide.placeholders[1].text_frame
        body.text = spec.bullets[0]
        for bullet in spec.bullets[1:]:
            paragraph = body.add_paragraph()
            paragraph.text = bullet
            paragraph.font.size = Pt(24)
        slide.notes_slide.notes_text_frame.text = spec.notes
    output.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(output))


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else OUTPUT
    build(target)
    print(f"Wrote {target}")
