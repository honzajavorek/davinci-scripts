"""Plan the Resolve markers of a clip from its analysis; pure, no I/O"""

from dataclasses import dataclass

TAG = "davinci-scripts:beats"

COLORS = {"beat": "Cream", "bar": "Sky", "half-phrase": "Yellow", "phrase": "Red"}

# Highest priority first: where levels share a frame, the first one wins
PRIORITY = ("phrase", "half-phrase", "bar", "beat")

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


def _name(level: str, index: int) -> str:
    if level == "beat":
        return "Beat"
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


def _skipped_spans(analysis: dict) -> list[str]:
    result = []
    for level in analysis["levels"]:
        spans = {(span["start"], span["end"]) for span in level["skipped"]}
        result += [
            f"{level['level']} {_clock(start)}–{_clock(end)}"
            for start, end in sorted(spans)
        ]
    return result


def analysis_note(analysis: dict) -> str:
    """The bars part of a clip's summary: the meter and the skipped spans"""
    if analysis["meter"] is None:
        return "no bars found"
    skipped = ", ".join(_skipped_spans(analysis)) or "none"
    return f"meter {analysis['meter']}; skipped {skipped}"
