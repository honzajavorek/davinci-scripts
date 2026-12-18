"""Serve the analysis requests that the Resolve script leaves in the shared folder"""

import json
import os
import time
from collections.abc import Callable
from pathlib import Path

from davinci_scripts.beats.audio import AudioError
from davinci_scripts.beats.cache import CacheError
from davinci_scripts.helper.markers import analysis_note, parse_fps, plan_markers
from davinci_scripts.helper.otio import error_timeline, marker_timeline
from davinci_scripts.helper.requests import Request, media_path, parse_stem

ROOT = Path.home() / "Movies" / "davinci-scripts"

# Only so that an error message can still reach the user when the rate is what failed
FALLBACK_RATE = 24.0


def result_for(
    request: Request, csv_bytes: bytes, analyse: Callable[[Path], dict]
) -> dict:
    """The OTIO timeline for a request: planned markers, or an error marker"""
    try:
        rate = parse_fps(request.timeline_fps)
    except ValueError as error:
        return error_timeline(str(error), FALLBACK_RATE)
    try:
        analysis = analyse(media_path(csv_bytes))
        markers = plan_markers(analysis, parse_fps(request.clip_fps), request.frames)
        return marker_timeline(markers, analysis_note(analysis), request.frames, rate)
    except (ValueError, AudioError, CacheError, OSError) as error:
        return error_timeline(str(error), rate)


def _write_result(results: Path, stem: str, timeline: dict) -> None:
    final = results / f"{stem}.otio"
    temporary = results / f"{stem}.otio.tmp"
    temporary.write_text(json.dumps(timeline))
    os.replace(temporary, final)


def _handle(path: Path, results: Path, analyse: Callable[[Path], dict]) -> None:
    try:
        request = parse_stem(path.stem)
    except ValueError as error:
        timeline = error_timeline(str(error), FALLBACK_RATE)
    else:
        timeline = result_for(request, path.read_bytes(), analyse)
    _write_result(results, path.stem, timeline)
    path.unlink()


def _delete_old_results(results: Path, now: float, keep: float) -> None:
    for path in results.glob("*.otio"):
        if now - path.stat().st_mtime > keep:
            path.unlink()


def serve(
    root: Path,
    analyse: Callable[[Path], dict],
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
    settle: float = 1.0,
    poll: float = 0.5,
    keep: float = 86400.0,
) -> int:
    """Handle every request until none is left, returning how many were handled"""
    requests = root / "requests"
    results = root / "results"
    requests.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    _delete_old_results(results, clock(), keep)
    handled = 0
    while True:
        pending = sorted(requests.glob("*.csv"))
        if not pending:
            return handled
        waiting = False
        for path in pending:
            if clock() - path.stat().st_mtime >= settle:
                _handle(path, results, analyse)
                handled += 1
            else:
                waiting = True
        if waiting:
            sleep(poll)
