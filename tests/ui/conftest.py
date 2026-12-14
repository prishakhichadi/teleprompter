import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from throughline.domain.deck_builder import build_deck
from throughline.domain.model import Deck, Slide


@pytest.fixture
def deck() -> Deck:
    return build_deck(
        [
            Slide(0, "Intro", (), "Cities are hotter than the countryside. Trees cool streets."),
            Slide(1, "Costs", (), "One tree costs three hundred dollars. It pays back twice."),
        ],
        title="Trees",
    )
