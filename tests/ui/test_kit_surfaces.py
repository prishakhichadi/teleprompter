import pytest
from PySide6.QtCore import Qt

from throughline.ui.kit.buttons import Button
from throughline.ui.kit.surfaces import (
    Card,
    EmptyState,
    IconTile,
    ListRow,
    ProgressBar,
    ScrollPage,
    SectionHeader,
    Skeleton,
    StatusBadge,
    divider,
)
from throughline.ui.motion import set_reduced_motion

pytestmark = pytest.mark.gui


@pytest.fixture(autouse=True)
def _instant_motion():
    set_reduced_motion(True)
    yield
    set_reduced_motion(False)


def test_interactive_card_clicks_by_mouse_and_keyboard(qtbot) -> None:
    card = Card(interactive=True)
    qtbot.addWidget(card)
    card.resize(200, 120)
    card.show()
    with qtbot.waitSignal(card.clicked):
        qtbot.mouseClick(card, Qt.MouseButton.LeftButton)
    with qtbot.waitSignal(card.clicked):
        qtbot.keyClick(card, Qt.Key.Key_Return)
    assert not card.grab().isNull()


def test_status_badge_text_and_tone(qtbot) -> None:
    badge = StatusBadge("Local only", "accent")
    qtbot.addWidget(badge)
    narrow = badge.sizeHint().width()
    badge.set_text("Cloud summaries on", "attention")
    assert badge.text() == "Cloud summaries on"
    assert badge.sizeHint().width() > narrow
    assert badge.accessibleName() == "Cloud summaries on"


def test_list_row_emits_clicked(qtbot) -> None:
    row = ListRow("Why cities need trees", "Rehearsed twice", icon="presentation")
    qtbot.addWidget(row)
    row.show()
    with qtbot.waitSignal(row.clicked):
        qtbot.mouseClick(row, Qt.MouseButton.LeftButton)
    assert row.subtitle.text() == "Rehearsed twice"


def test_progress_bar_values(qtbot) -> None:
    bar = ProgressBar()
    qtbot.addWidget(bar)
    bar.show()
    bar.set_value(1.7)
    assert bar.value() == 1.0
    bar.set_value(None)
    assert bar.value() is None
    assert bar.accessibleDescription() == "Working"
    bar.set_value(0.25)
    assert bar.accessibleDescription() == "25 percent"


def test_static_surfaces_render(qtbot) -> None:
    page = ScrollPage()
    qtbot.addWidget(page)
    page.body.addWidget(SectionHeader("Recent", Button("See all", variant="ghost")))
    page.body.addWidget(divider())
    page.body.addWidget(IconTile("mic"))
    page.body.addWidget(Skeleton(12))
    page.body.addWidget(EmptyState("presentation", "Nothing yet", "Open a deck.", [Button("Open")]))
    page.resize(600, 500)
    page.show()
    assert not page.grab().isNull()
