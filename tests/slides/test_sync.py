from throughline.domain.events import SlideChangeSource
from throughline.slides.sync import SlideSync, is_presentation_app


class FakeProbe:
    def __init__(self, values):
        self.values = list(values)

    def current_slide(self):
        return self.values.pop(0) if self.values else None


def test_presentation_app_detection() -> None:
    assert is_presentation_app("microsoft powerpoint")
    assert is_presentation_app("keynote")
    assert not is_presentation_app("slack")


def test_probe_reports_only_changes() -> None:
    seen = []
    sync = SlideSync(
        lambda i, s: seen.append((i, s)),
        lambda step: None,
        probe=FakeProbe([0, 0, 2]),
        follow_keys=False,
    )
    for _ in range(3):
        sync.poll_once()
    assert seen == [
        (0, SlideChangeSource.PRESENTATION_APP),
        (2, SlideChangeSource.PRESENTATION_APP),
    ]
    assert sync.probe_active


def test_keys_followed_only_in_presentation_app_without_probe() -> None:
    steps = []
    front = {"name": "keynote"}
    sync = SlideSync(
        lambda i, s: None,
        steps.append,
        probe=None,
        follow_keys=False,
        frontmost=lambda: front["name"],
    )
    sync.handle_key("right")
    sync.handle_key("page_up")
    sync.handle_key("a")
    front["name"] = "slack"
    sync.handle_key("right")
    assert steps == [1, -1]


def test_keys_ignored_while_probe_answers() -> None:
    steps = []
    sync = SlideSync(
        lambda i, s: None,
        steps.append,
        probe=FakeProbe([3]),
        follow_keys=False,
        frontmost=lambda: "keynote",
    )
    sync.poll_once()
    sync.handle_key("right")
    assert steps == []
