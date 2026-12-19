import pytest
from analysis_builders import analysis, level

from davinci_scripts.helper.markers import (
    Marker,
    analysis_note,
    frames_from_timecode,
    parse_fps,
    plan_markers,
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
    ]


def test_beats_are_not_marked():
    result = analysis(level("beat", [1.0, 2.0, 3.0]))
    assert plan_markers(result, 25.0, 1000) == []


def test_plan_markers_frame_rounding_and_bounds():
    # 23.976 fps, 240-frame clip: 9.98 s is frame 239, 10.0 s is frame 240 (dropped)
    ntsc = parse_fps("23.976")
    bars = analysis(level("bar", [0.0, 1.0, 2.0, 9.98, 10.0]))
    assert [m.frame for m in plan_markers(bars, ntsc, 240)] == [0, 24, 48, 239]

    # 25 fps: 0.52 s is frame 13, 1.234 s is frame 31, -0.04 s is dropped
    bars25 = analysis(level("bar", [-0.04, 0.52, 1.234]))
    assert [m.frame for m in plan_markers(bars25, 25.0, 100)] == [13, 31]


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


@pytest.mark.parametrize(
    "value, expected",
    [
        ("24", 24.0),
        ("30", 30.0),
        ("50", 50.0),
        ("60", 60.0),
        ("25", 25.0),
        ("29.97", 30000 / 1001),
        ("29.97 DF", 30000 / 1001),
        ("59.94", 60000 / 1001),
        ("59.94 DF", 60000 / 1001),
        ("23.976", 24000 / 1001),
    ],
)
def test_parse_fps_standard_rates(value, expected):
    assert parse_fps(value) == pytest.approx(expected)


def test_parse_fps_unknown_raises():
    with pytest.raises(ValueError):
        parse_fps("24.0")


def test_analysis_note_with_meter():
    result = analysis(
        level("beat", [1.0]),
        level("bar", [], skipped=[(60.0, 75.0)]),
        level("half-phrase", []),
        level("phrase", []),
    )  # meter 4
    assert analysis_note(result) == "meter 4; skipped bar 1:00–1:15"


def test_analysis_note_shows_bar_gaps_once_and_phrase_only_gaps_separately():
    gaps = [(32.0, 39.0)]
    result = analysis(
        level("bar", [1.0], skipped=gaps),
        level("half-phrase", [], skipped=[*gaps, (0.0, 10.0)]),
        level("phrase", [], skipped=[(0.0, 10.0), *gaps]),
    )
    assert (
        analysis_note(result) == "meter 4; skipped bar 0:32–0:39; no phrases 0:00–0:10"
    )


def test_analysis_note_with_only_phrase_gaps():
    result = analysis(
        level("bar", [1.0]),
        level("phrase", [], skipped=[(60.0, 70.0)]),
    )
    assert analysis_note(result) == "meter 4; no phrases 1:00–1:10"


def test_analysis_note_without_skipped_spans():
    assert analysis_note(analysis()) == "meter 4; skipped none"


def test_analysis_note_without_bars():
    result = {**analysis(), "meter": None}
    assert analysis_note(result) == "no bars found"


@pytest.mark.parametrize(
    ("tc", "fps", "frames"),
    [
        ("00:01:38:00", "24", 2352),
        ("00:00:01:00", "23.976", 24),
        ("00:00:00:07", "25", 7),
        ("00:01:00;02", "29.97 DF", 1800),
        ("00:10:00;00", "29.97 DF", 17982),
        ("00:01:00;04", "59.94 DF", 3600),
        ("00:10:00;00", "59.94 DF", 35964),
        ("00:01:00:00", "29.97", 1800),
    ],
)
def test_frames_from_drop_frame_timecode(tc, fps, frames):
    assert frames_from_timecode(tc, fps) == frames


@pytest.mark.parametrize(
    ("tc", "fps"),
    [
        ("", "24"),
        ("1:38:00", "24"),
        ("00:01:38", "24"),
        ("00:01:38:00:00", "24"),
        ("00:01:38.00", "24"),
        ("aa:01:38:00", "24"),
        ("00:60:00:00", "24"),
        ("00:00:60:00", "24"),
        ("00:00:01:24", "24"),
        ("00:00:01;00", "24"),
        ("00:01:00;00", "29.97 DF"),
        ("00:01:00:01", "29.97 DF"),
        ("00:01:00;02", "48"),
        ("00:01:00;02", "60"),
        ("00:01:00;02", "30"),
        ("00:01:00;02", "29.97"),
        ("00:00:01:00", "7"),
    ],
)
def test_frames_from_timecode_rejects(tc, fps):
    with pytest.raises(ValueError):
        frames_from_timecode(tc, fps)
