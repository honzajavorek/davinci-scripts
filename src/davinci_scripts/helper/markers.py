"""Plan the Resolve markers of a clip from its analysis; pure, no I/O"""

import re
from dataclasses import dataclass

TAG = "davinci-scripts:beats"

COLORS = {"bar": "Sky", "half-phrase": "Yellow", "phrase": "Red"}

# Highest priority first: where levels share a frame, the first one wins
PRIORITY = ("phrase", "half-phrase", "bar")

# Resolve's FPS strings; fractional rates are n * 1000 / 1001
FPS_VALUES = {
    "16": 16.0,
    "18": 18.0,
    "23.976": 24000 / 1001,
    "24": 24.0,
    "25": 25.0,
    "29.97": 30000 / 1001,
    "29.97 DF": 30000 / 1001,
    "30": 30.0,
    "47.952": 48000 / 1001,
    "48": 48.0,
    "50": 50.0,
    "59.94": 60000 / 1001,
    "59.94 DF": 60000 / 1001,
    "60": 60.0,
    "72": 72.0,
    "95.904": 96000 / 1001,
    "96": 96.0,
    "100": 100.0,
    "119.88": 120000 / 1001,
    "120": 120.0,
}


TIMECODE = re.compile(r"([0-9]{2}):([0-9]{2}):([0-9]{2})([:;])([0-9]{2})")

# Frame numbers dropped per minute, by Resolve's drop-frame rate
DROPPED = {"29.97 DF": 2, "59.94 DF": 4}


@dataclass(frozen=True)
class Marker:
    frame: int
    color: str
    name: str
    note: str
    level: str


def parse_fps(value: str) -> float:
    """Resolve's FPS property as a number; any other value is an error"""
    try:
        return FPS_VALUES[value]
    except KeyError:
        raise ValueError(f"Unsupported frame rate: {value!r}") from None


def frames_from_timecode(tc: str, fps_name: str) -> int:
    """The frame count of a duration timecode at one of Resolve's frame rates"""
    rate = parse_fps(fps_name)
    match = TIMECODE.fullmatch(tc)
    if match is None:
        raise ValueError(f"Not a timecode: {tc!r}")
    hours, minutes, seconds, separator, frames = match.groups()
    hours, minutes, seconds, frames = map(int, (hours, minutes, seconds, frames))
    nominal = round(rate)
    if minutes > 59 or seconds > 59 or frames >= nominal:
        raise ValueError(f"Not a timecode at {fps_name}: {tc!r}")
    total = (hours * 3600 + minutes * 60 + seconds) * nominal + frames
    if separator == ":" and not fps_name.endswith(" DF"):
        return total
    dropped = DROPPED.get(fps_name)
    if dropped is None:
        raise ValueError(f"No drop-frame timecode at {fps_name}: {tc!r}")
    if seconds == 0 and minutes % 10 != 0 and frames < dropped:
        raise ValueError(f"Dropped frame number in {tc!r}")
    all_minutes = hours * 60 + minutes
    return total - dropped * (all_minutes - all_minutes // 10)


def _name(level: str, index: int) -> str:
    if level == "bar":
        return f"Bar {index + 1}"
    if level == "half-phrase":
        return "4 bars"
    return f"Phrase {index + 1}"


def _level_markers(level: dict, fps: float, frames: int) -> dict[int, Marker]:
    name = level["level"]
    note = f"{name}, confidence {level['confidence']:.2f}"
    markers = {}
    for index, time in enumerate(sorted(level["times"])):
        frame = round(time * fps)
        if 0 <= frame < frames:
            markers.setdefault(
                frame,
                Marker(frame, COLORS[name], _name(name, index), note, name),
            )
    return markers


def plan_markers(analysis: dict, fps: float, frames: int) -> list[Marker]:
    """One marker per frame inside the clip, the highest level winning"""
    by_level = {level["level"]: level for level in analysis["levels"]}
    chosen: dict[int, Marker] = {}
    for name in PRIORITY:
        for frame, marker in _level_markers(by_level[name], fps, frames).items():
            chosen.setdefault(frame, marker)
    return [chosen[frame] for frame in sorted(chosen)]


def _clock(seconds: float) -> str:
    whole = int(seconds)
    return f"{whole // 60}:{whole % 60:02d}"


def _level_spans(analysis: dict, name: str) -> set[tuple[float, float]]:
    level = next(lvl for lvl in analysis["levels"] if lvl["level"] == name)
    return {(span["start"], span["end"]) for span in level["skipped"]}


def _clocks(spans) -> str:
    return ", ".join(f"{_clock(start)}–{_clock(end)}" for start, end in sorted(spans))


def analysis_note(analysis: dict) -> str:
    """The bars part of a clip's summary: the meter and the skipped spans"""
    if analysis["meter"] is None:
        return "no bars found"
    bar_gaps = _level_spans(analysis, "bar")
    phrase_gaps = _level_spans(analysis, "phrase") - bar_gaps  # not the bar gaps again
    parts = []
    if bar_gaps:
        parts.append(f"skipped bar {_clocks(bar_gaps)}")
    if phrase_gaps:
        parts.append(f"no phrases {_clocks(phrase_gaps)}")
    return f"meter {analysis['meter']}; " + ("; ".join(parts) or "skipped none")
