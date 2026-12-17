"""Resolve script: put beat, bar and phrase markers on the selected clips"""

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from davinci_scripts.resolve.markers import (
    TAG,
    Marker,
    parse_fps,
    pick_clips,
    plan_markers,
    summary_line,
)

UV = "/opt/homebrew/bin/uv"
NOTHING_SELECTED = "Select clips in the Media Pool or on the timeline first."


class AnalysisFailed(RuntimeError):
    """The analyser exited with an error; the message is what it printed to stderr"""


class MarkerError(RuntimeError):
    """Resolve refused to change a marker"""


@dataclass
class ApplyReport:
    added: dict[str, int] = field(default_factory=dict)
    skipped_foreign: int = 0
    removed: int = 0


def analyse(path: str, repo: Path) -> dict:
    """Run the beats command of this project on a media file"""
    command = [UV, "run", "--project", str(repo), "davinci-scripts", "beats", path]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise AnalysisFailed(result.stderr.strip())
    return json.loads(result.stdout)


def apply_markers(item, markers: list[Marker]) -> ApplyReport:
    """Replace this script's markers on a clip; markers of others are never touched"""
    existing = item.GetMarkers()
    report = ApplyReport(removed=_remove_own(item, existing))
    foreign = {frame for frame, info in existing.items() if info["customData"] != TAG}
    for marker in markers:
        if marker.frame in foreign:
            report.skipped_foreign += 1
            continue
        added = item.AddMarker(
            marker.frame, marker.color, marker.name, marker.note, 1, TAG
        )
        if not added:
            raise MarkerError(f"Resolve refused a marker at frame {marker.frame}")
        report.added[marker.level] = report.added.get(marker.level, 0) + 1
    return report


def _remove_own(item, existing: dict) -> int:
    own = [frame for frame, info in existing.items() if info["customData"] == TAG]
    for frame in own:
        if not item.DeleteMarkerAtFrame(frame):
            raise MarkerError(f"Resolve refused to delete the marker at frame {frame}")
    return len(own)


def main(resolve, repo: Path, log=print) -> None:
    """Mark the selected clips, logging one line per clip"""
    project = resolve.GetProjectManager().GetCurrentProject()
    media_pool = project.GetMediaPool()
    timeline = project.GetCurrentTimeline()
    timeline_items = timeline.GetSelectedClips() if timeline is not None else []
    clips = pick_clips(
        resolve.GetCurrentPage(), timeline_items, media_pool.GetSelectedClips()
    )
    if not clips:
        log(NOTHING_SELECTED)
        return
    for clip in clips:
        _mark_clip(clip, repo, log)


def _mark_clip(clip, repo: Path, log) -> None:
    name = clip.GetName()
    path = clip.GetClipProperty("File Path")
    if not path:
        log(f"{name}: skipped, it has no file (a generator or compound clip).")
        return
    try:
        analysis = analyse(path, repo)
        markers = plan_markers(
            analysis,
            parse_fps(clip.GetClipProperty("FPS")),
            int(clip.GetClipProperty("Frames")),
        )
        report = apply_markers(clip, markers)
    except (AnalysisFailed, OSError, ValueError, MarkerError) as error:
        log(f"{name}: failed: {error}")
        return
    log(summary_line(name, analysis, report.added, report.skipped_foreign))
