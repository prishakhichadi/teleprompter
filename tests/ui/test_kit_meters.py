from throughline.ui.kit.meters import BreathingDot, MicVisualizer, rms_to_level
from throughline.ui.motion import set_reduced_motion


def test_rms_maps_to_a_perceptual_scale() -> None:
    assert rms_to_level(0.0) == 0.0
    assert rms_to_level(1.0) == 1.0
    assert 0.4 < rms_to_level(0.03) < 0.6


def test_visualizer_attacks_fast_releases_slowly_and_scrolls(qtbot) -> None:
    meter = MicVisualizer(10)
    qtbot.addWidget(meter)
    meter.set_rms(0.3)
    meter._tick()
    loud = meter.display_level
    assert loud > 0.4
    assert meter.history()[-1] == loud
    meter.set_rms(0.0)
    meter._tick()
    assert 0 < meter.display_level < loud
    assert len(meter.history()) == 10


def test_breathing_dot_breathes_only_while_listening(qtbot) -> None:
    dot = BreathingDot("listening")
    qtbot.addWidget(dot)
    assert dot.is_animating()
    dot.set_state("paused")
    assert not dot.is_animating()
    assert dot.phase() == 0.5


def test_breathing_dot_holds_still_with_reduced_motion(qtbot) -> None:
    set_reduced_motion(True)
    try:
        dot = BreathingDot("listening")
        qtbot.addWidget(dot)
        assert not dot.is_animating()
    finally:
        set_reduced_motion(False)


def test_visualizer_can_be_muted_while_paused(qtbot) -> None:
    from throughline.ui.kit.meters import MicVisualizer

    meter = MicVisualizer(8)
    qtbot.addWidget(meter)
    assert meter.is_active()
    meter.set_active(False)
    assert not meter.is_active()
