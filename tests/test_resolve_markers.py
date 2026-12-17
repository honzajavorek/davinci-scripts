import pytest
from fake_resolve import FakeMediaPoolItem, FakeTimelineItem

from davinci_scripts.resolve.markers import Marker, parse_fps, pick_clips, plan_markers


def level(name, times, confidence=1.0, skipped=()):
    return {
        "level": name,
        "times": list(times),
        "skipped": [{"start": start, "end": end} for start, end in skipped],
        "confidence": confidence,
    }


def analysis(*levels):
    """An analysis with all four levels; the ones not given are empty"""
    given = {item["level"]: item for item in levels}
    names = ("beat", "bar", "half-phrase", "phrase")
    full = [given.get(name, level(name, [])) for name in names]
    return {"version": 1, "duration": 100.0, "meter": 4, "levels": full}


def test_plan_markers_priority():
    result = analysis(
        level("beat", [1.0, 2.0, 3.0]),
        level("bar", [1.0, 2.0], 0.75),
        level("half-phrase", []),
        level("phrase", [1.0], 0.25),
    )
    assert plan_markers(result, 25.0, 1000) == [
        Marker(25, "Red", "Phrase 1", "phrase, confidence 0.25", "phrase"),
        Marker(50, "Sky", "Bar 2", "bar, confidence 0.75", "bar"),
        Marker(75, "Cream", "Beat", "beat, confidence 1.00", "beat"),
    ]


def test_plan_markers_frame_rounding_and_bounds():
    assert parse_fps("25") == 25.0
    assert parse_fps("23.976") == pytest.approx(23.976, abs=0.001)
    assert parse_fps("29.97 DF") == pytest.approx(29.97, abs=0.01)
    with pytest.raises(ValueError):
        parse_fps("abc")

    # 23.976 fps, 240-frame clip: 9.98 s is frame 239, 10.0 s is frame 240 (dropped)
    ntsc = parse_fps("23.976")
    beats = analysis(level("beat", [0.0, 1.0, 2.0, 9.98, 10.0]))
    assert [m.frame for m in plan_markers(beats, ntsc, 240)] == [0, 24, 48, 239]

    # 25 fps: 0.52 s is frame 13, 1.234 s is frame 31, -0.04 s is dropped
    beats25 = analysis(level("beat", [-0.04, 0.52, 1.234]))
    assert [m.frame for m in plan_markers(beats25, 25.0, 100)] == [13, 31]


def test_bar_numbering_counts_confident_bars():
    result = analysis(
        level("bar", [2.0, 4.0, 6.0], 0.5),
        level("half-phrase", [8.0]),
        level("phrase", []),
    )
    assert plan_markers(result, 1.0, 100) == [
        Marker(2, "Sky", "Bar 1", "bar, confidence 0.50", "bar"),
        Marker(4, "Sky", "Bar 2", "bar, confidence 0.50", "bar"),
        Marker(6, "Sky", "Bar 3", "bar, confidence 0.50", "bar"),
        Marker(8, "Yellow", "4 bars", "half-phrase, confidence 1.00", "half-phrase"),
    ]


def test_pick_clips_by_page():
    a = FakeMediaPoolItem("a")
    b = FakeMediaPoolItem("b")
    pool = FakeMediaPoolItem("pool")
    edit = [FakeTimelineItem(a), FakeTimelineItem(a), FakeTimelineItem(b)]
    assert pick_clips("edit", edit, [pool]) == [a, b]
    assert pick_clips("cut", [FakeTimelineItem(b)], [pool]) == [b]
    assert pick_clips("media", [FakeTimelineItem(a)], [pool]) == [pool]
    assert pick_clips("edit", [], [pool, pool]) == [pool]
    assert pick_clips("edit", [FakeTimelineItem(None), FakeTimelineItem(a)], []) == [a]
    assert pick_clips("media", [], [None, pool]) == [pool]
