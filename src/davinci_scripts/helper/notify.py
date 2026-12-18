"""Tell the user what the helper did with a request through a macOS notification"""

import subprocess
from collections.abc import Callable

from davinci_scripts.helper.markers import PRIORITY, Marker

# Seconds; a hung osascript must not block the serve loop
TIMEOUT = 10

LEVELS = tuple(reversed(PRIORITY))


def level_counts(markers: list[Marker]) -> dict[str, int]:
    """How many planned markers there are on each level, the highest level first"""
    counts = dict.fromkeys(LEVELS, 0)
    for marker in markers:
        counts[marker.level] += 1
    return counts


def message(name: str, counts: dict[str, int], summary: str) -> tuple[str, str]:
    """The notification title and body for a clip that was analysed"""
    line = ", ".join(f"{level} {count}" for level, count in counts.items())
    return f"Beat Markers: {name}", f"{line}\n{summary}"


def failure(name: str, error: str) -> tuple[str, str]:
    """The notification title and body for a clip that failed"""
    return f"Beat Markers failed: {name}", error


def _quoted(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def show(title: str, body: str, run: Callable = subprocess.run) -> None:
    """Display a macOS notification, raising when osascript fails"""
    script = f"display notification {_quoted(body)} with title {_quoted(title)}"
    run(["osascript", "-e", script], check=True, capture_output=True, timeout=TIMEOUT)
