"""Tell the user what the helper did with a request through a macOS notification"""

import subprocess
from collections.abc import Callable

from davinci_scripts.helper.markers import PRIORITY
from davinci_scripts.helper.otio import ERROR, SUMMARY

# Seconds; a hung osascript must not block the serve loop
TIMEOUT = 10

LEVELS = tuple(reversed(PRIORITY))


def message(name: str, timeline: dict) -> tuple[str, str]:
    """The notification title and body for a result timeline"""
    markers = timeline["tracks"]["markers"]
    notes = {m["name"]: m["metadata"]["Resolve_OTIO"]["Note"] for m in markers}
    if ERROR in notes:
        return f"Beat Markers failed: {name}", notes[ERROR]
    counts = dict.fromkeys(LEVELS, 0)
    for marker in markers:
        if marker["name"] != SUMMARY:
            # the note starts with the level, see _level_markers in markers.py
            counts[marker["metadata"]["Resolve_OTIO"]["Note"].split(",")[0]] += 1
    line = ", ".join(f"{level} {count}" for level, count in counts.items())
    return f"Beat Markers: {name}", f"{line}\n{notes[SUMMARY]}"


def _quoted(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def show(title: str, body: str, run: Callable = subprocess.run) -> None:
    """Display a macOS notification, raising when osascript fails"""
    script = f"display notification {_quoted(body)} with title {_quoted(title)}"
    run(["osascript", "-e", script], check=True, capture_output=True, timeout=TIMEOUT)
