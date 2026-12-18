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
    rate = 30000 / 1001
    t = marker_timeline(
        [Marker(2, "Cream", "Beat", "beat, confidence 1.00", "beat")],
        "x",
        frames=10,
        rate=rate,
    )
    for m in t["tracks"]["markers"]:
        assert m["marked_range"]["start_time"]["rate"] == rate
        assert m["marked_range"]["duration"]["rate"] == rate
    gap = t["tracks"]["children"][0]["children"][0]
    assert gap["source_range"]["start_time"]["rate"] == rate
    assert gap["source_range"]["duration"]["rate"] == rate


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


def test_timeline_has_exactly_resolve_export_keys():
    t = marker_timeline(
        [Marker(1, "Cream", "Beat", "beat, confidence 1.00", "beat")],
        "x",
        frames=5,
        rate=25.0,
    )
    assert set(t) == {
        "OTIO_SCHEMA",
        "metadata",
        "name",
        "global_start_time",
        "tracks",
    }
    assert t["metadata"] == {"Resolve_OTIO": {"Resolve OTIO Meta Version": "1.0"}}
    assert t["name"] == ""

    stack = t["tracks"]
    assert set(stack) == {
        "OTIO_SCHEMA",
        "metadata",
        "name",
        "source_range",
        "effects",
        "markers",
        "enabled",
        "children",
    }
    assert stack["metadata"] == {}
    assert stack["source_range"] is None
    assert stack["effects"] == []
    assert stack["enabled"] is True
    assert len(stack["markers"]) == 2

    (track,) = stack["children"]
    assert set(track) == {
        "OTIO_SCHEMA",
        "metadata",
        "name",
        "source_range",
        "effects",
        "markers",
        "enabled",
        "children",
        "kind",
    }
    assert track["kind"] == "Video"
    assert track["metadata"] == {"Resolve_OTIO": {"Locked": False}}
    assert track["markers"] == []
    assert track["source_range"] is None

    (gap,) = track["children"]
    assert set(gap) == {
        "OTIO_SCHEMA",
        "metadata",
        "name",
        "source_range",
        "effects",
        "markers",
        "enabled",
    }
    assert gap["metadata"] == {}
    assert gap["markers"] == []

    for m in stack["markers"]:
        assert set(m) == {
            "OTIO_SCHEMA",
            "metadata",
            "name",
            "color",
            "marked_range",
        }
