import pytest
from analysis_builders import analysis, level
from fake_resolve import FakeMediaPoolItem, FakeTimelineItem

from davinci_scripts.resolve.markers import (
    Marker,
    parse_fps,
    pick_clips,
    plan_markers,
    summary_line,
)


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


def test_summary_lists_skipped_spans_per_level_without_duplicates():
    result = analysis(
        level("bar", [1.0], skipped=[(32.0, 39.0), (32.0, 39.0)]),
        level("phrase", [], skipped=[(0.0, 10.0)]),
    )
    line = summary_line("Clip", result, {}, 0)
    assert line == (
        "Clip: no markers; meter 4; skipped bar 0:32–0:39, phrase 0:00–0:10; "
        "0 foreign markers skipped"
    )


def test_summary_without_bars_says_so():
    result = {**analysis(), "meter": None}
    line = summary_line("Clip", result, {"beat": 2}, 1)
    assert line == "Clip: beat 2; no bars found; 1 foreign marker skipped"
