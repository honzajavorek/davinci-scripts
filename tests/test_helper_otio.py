import json

from davinci_scripts.helper.markers import Marker
from davinci_scripts.helper.otio import ERROR, SUMMARY, error_timeline, marker_timeline


def test_marker_timeline_markers_and_summary():
    t = marker_timeline(
        [Marker(25, "Red", "Phrase 1", "phrase, confidence 0.50", "phrase")],
        "meter 4; skipped none",
        frames=100,
        rate=24.0,
    )
    markers = t["tracks"]["markers"]
    assert [
        (
            m["name"],
            m["marked_range"]["start_time"]["value"],
            m["metadata"]["Resolve_OTIO"]["Note"],
        )
        for m in markers
    ] == [
        ("Phrase 1", 25, "phrase, confidence 0.50"),
        (SUMMARY, 100, "meter 4; skipped none"),
    ]
    assert all(m["marked_range"]["start_time"]["rate"] == 24.0 for m in markers)
    gap = t["tracks"]["children"][0]["children"][0]
    assert gap["OTIO_SCHEMA"] == "Gap.1"
    assert gap["source_range"]["duration"]["value"] == 101
    assert t["global_start_time"] == {
        "OTIO_SCHEMA": "RationalTime.1",
        "rate": 24.0,
        "value": 86400,
    }


def test_marker_timeline_fractional_rate_start():
    t = marker_timeline([], "meter 4; skipped none", frames=10, rate=30000 / 1001)
    assert t["global_start_time"]["value"] == 108000


def test_error_timeline():
    t = error_timeline("analysis failed", rate=25.0)
    (marker,) = t["tracks"]["markers"]
    assert marker["name"] == ERROR
    assert marker["marked_range"]["start_time"]["value"] == 0
    assert marker["metadata"]["Resolve_OTIO"]["Note"] == "analysis failed"
    gap = t["tracks"]["children"][0]["children"][0]
    assert gap["source_range"]["duration"]["value"] == 1


def test_timeline_is_json_serialisable():
    markers = [Marker(1, "Cream", "Beat", "beat, confidence 1.00", "beat")]
    json.dumps(marker_timeline(markers, "x", frames=5, rate=25.0))
    json.dumps(error_timeline("x", rate=25.0))
