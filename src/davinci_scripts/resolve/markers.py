"""Plan the Resolve markers of a clip from its analysis; pure, no Resolve calls"""

from dataclasses import dataclass

TAG = "davinci-scripts:beats"

COLORS = {"beat": "Cream", "bar": "Sky", "half-phrase": "Yellow", "phrase": "Red"}

# Highest priority first: where levels share a frame, the first one wins
PRIORITY = ("phrase", "half-phrase", "bar", "beat")

# Display order in the summary line
SUMMARY_ORDER = ("beat", "bar", "half-phrase", "phrase")

FPS_VALUES = {"25": 25.0, "23.976": 24000 / 1001, "29.97 DF": 30000 / 1001}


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


def pick_clips(page: str, timeline_items: list, pool_items: list) -> list:
    """The clips to mark: the timeline selection on Edit or Cut, else the pool selection"""
    if page in ("edit", "cut") and timeline_items:
        clips = [item.GetMediaPoolItem() for item in timeline_items]
    else:
        clips = pool_items
    result = []
    for clip in clips:
        if clip is not None and clip not in result:
            result.append(clip)
    return result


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


def summary_line(name: str, analysis: dict, added: dict, skipped_foreign: int) -> str:
    """One line per clip for the log"""
    counts = ", ".join(
        f"{level} {added[level]}" for level in SUMMARY_ORDER if added.get(level)
    )
    if analysis["meter"] is None:
        bars = "no bars found"
    else:
        skipped = ", ".join(_skipped_spans(analysis)) or "none"
        bars = f"meter {analysis['meter']}; skipped {skipped}"
    plural = "" if skipped_foreign == 1 else "s"
    return (
        f"{name}: {counts or 'no markers'}; {bars}; "
        f"{skipped_foreign} foreign marker{plural} skipped"
    )
