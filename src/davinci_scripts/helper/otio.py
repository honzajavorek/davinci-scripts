"""Build the OTIO timelines that carry a clip's markers back into Resolve; pure, no I/O"""

from davinci_scripts.helper.markers import Marker

SUMMARY = "davinci-scripts:summary"
ERROR = "davinci-scripts:error"

MARKER_COLOR = "RED"


def _rational(value: int, rate: float) -> dict:
    return {"OTIO_SCHEMA": "RationalTime.1", "rate": rate, "value": value}


def _marker(frame: int, name: str, note: str, rate: float) -> dict:
    return {
        "OTIO_SCHEMA": "Marker.2",
        "name": name,
        "color": MARKER_COLOR,
        "marked_range": {
            "OTIO_SCHEMA": "TimeRange.1",
            "start_time": _rational(frame, rate),
            "duration": _rational(1, rate),
        },
        "metadata": {"Resolve_OTIO": {"Keywords": [], "Note": note}},
    }


def _timeline(markers: list[dict], gap: int, rate: float) -> dict:
    return {
        "OTIO_SCHEMA": "Timeline.1",
        "metadata": {"Resolve_OTIO": {"Resolve OTIO Meta Version": "1.0"}},
        "name": "",
        "global_start_time": _rational(3600 * round(rate), rate),
        "tracks": {
            "OTIO_SCHEMA": "Stack.1",
            "metadata": {},
            "name": "",
            "source_range": None,
            "effects": [],
            "markers": markers,
            "enabled": True,
            "children": [
                {
                    "OTIO_SCHEMA": "Track.1",
                    "metadata": {"Resolve_OTIO": {"Locked": False}},
                    "name": "Video 1",
                    "source_range": None,
                    "effects": [],
                    "markers": [],
                    "enabled": True,
                    "children": [
                        {
                            "OTIO_SCHEMA": "Gap.1",
                            "metadata": {},
                            "name": "",
                            "source_range": {
                                "OTIO_SCHEMA": "TimeRange.1",
                                "duration": _rational(gap, rate),
                                "start_time": _rational(0, rate),
                            },
                            "effects": [],
                            "markers": [],
                            "enabled": True,
                        }
                    ],
                    "kind": "Video",
                }
            ],
        },
    }


def marker_timeline(
    markers: list[Marker], summary: str, frames: int, rate: float
) -> dict:
    """A timeline with the planned markers and the analyser summary one frame past the clip"""
    planned = [_marker(m.frame, m.name, m.note, rate) for m in markers]
    summary_marker = _marker(frames, SUMMARY, summary, rate)
    return _timeline(planned + [summary_marker], frames + 1, rate)


def error_timeline(message: str, rate: float) -> dict:
    """A timeline with a single error marker that carries the error message"""
    return _timeline([_marker(0, ERROR, message, rate)], 1, rate)
