"""Serve the analysis requests that the Resolve script leaves in the shared folder"""

import json
import os
import sys
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from davinci_scripts.beats.audio import AudioError
from davinci_scripts.beats.cache import CacheError
from davinci_scripts.helper.markers import (
    analysis_note,
    frames_from_timecode,
    plan_markers,
)
from davinci_scripts.helper.notify import failure, level_counts, message, show
from davinci_scripts.helper.otio import error_timeline, marker_timeline
from davinci_scripts.helper.requests import ClipInfo, Request, clip_info, parse_stem

ROOT = Path.home() / "Movies" / ".davinci-scripts"

# Only for a request whose name doesn't parse, so that the error can still reach the user
FALLBACK_RATE = 24.0


@dataclass(frozen=True)
class Result:
    """The OTIO timeline for a request and what to tell the user about it"""

    timeline: dict
    counts: dict[str, int] | None  # None when the request failed
    text: str  # the analyser's summary, or the error message

    def notice(self, name: str) -> tuple[str, str]:
        if self.counts is None:
            return failure(name, self.text)
        return message(name, self.counts, self.text)


def _failed(error: str, rate: float) -> Result:
    return Result(error_timeline(error, rate), None, error)


def result_for(
    request: Request, info: ClipInfo, analyse: Callable[[Path], dict]
) -> Result:
    """The result for a request: planned markers, or an error marker"""
    rate = request.timeline_rate
    try:
        frames = frames_from_timecode(info.duration_tc, request.clip_fps)
        analysis = analyse(info.path)
        markers = plan_markers(analysis, request.clip_rate, frames)
        summary = analysis_note(analysis)
        timeline = marker_timeline(markers, summary, frames, rate)
        return Result(timeline, level_counts(markers), summary)
    except (ValueError, AudioError, CacheError, OSError) as error:
        return _failed(str(error), rate)


def log_line(stem: str, result: Result) -> str:
    """One line for the log: the request name, which carries the clip and project rates, and its outcome"""
    return f"{stem}: {'error' if result.counts is None else 'result'}"


def _write_result(results: Path, stem: str, timeline: dict) -> None:
    final = results / f"{stem}.otio"
    temporary = results / f"{stem}.otio.tmp"
    temporary.write_text(json.dumps(timeline))
    os.replace(temporary, final)


def _result_for_file(path: Path, analyse: Callable[[Path], dict]) -> tuple[Result, str]:
    """The result for a request file and the name to show for it"""
    try:
        request = parse_stem(path.stem)
    except ValueError as error:
        return _failed(str(error), FALLBACK_RATE), path.stem
    rate = request.timeline_rate
    try:
        info = clip_info(path.read_bytes())
    except ValueError as error:
        return _failed(str(error), rate), path.stem
    except FileNotFoundError:
        raise  # another instance took the request, and its result must stay
    except Exception as error:  # noqa: BLE001 - one request must not block the others
        traceback.print_exc(file=sys.stderr)
        return _failed(f"{type(error).__name__}: {error}", rate), path.stem
    try:
        return result_for(request, info, analyse), info.path.name
    except Exception as error:  # noqa: BLE001 - one request must not block the others
        traceback.print_exc(file=sys.stderr)
        return _failed(f"{type(error).__name__}: {error}", rate), info.path.name


def _notify(notify: Callable[[str, str], None], title: str, body: str) -> None:
    try:
        notify(title, body)
    except Exception:  # noqa: BLE001 - the result is already written
        traceback.print_exc(file=sys.stderr)


def _handle(
    path: Path,
    results: Path,
    analyse: Callable[[Path], dict],
    notify: Callable[[str, str], None],
) -> bool:
    name = path.stem
    try:
        result, name = _result_for_file(path, analyse)
        _write_result(results, path.stem, result.timeline)
        path.unlink()
        print(log_line(path.stem, result), flush=True)
        _notify(notify, *result.notice(name))
    except FileNotFoundError:
        return False  # another instance took it
    except Exception as error:  # noqa: BLE001 - never leave a poison request behind
        traceback.print_exc(file=sys.stderr)
        _notify(notify, *failure(name, f"{type(error).__name__}: {error}"))
        failed = path.parent / "failed"
        failed.mkdir(exist_ok=True)
        os.replace(path, failed / path.name)
        return False
    return True


def _delete_old_results(results: Path, now: float, keep: float) -> None:
    for pattern in ("*.otio", "*.otio.tmp"):
        for path in results.glob(pattern):
            try:
                if now - path.stat().st_mtime > keep:
                    path.unlink()
            except FileNotFoundError:
                pass


def _age(path: Path, now: float) -> float | None:
    try:
        return now - path.stat().st_mtime
    except FileNotFoundError:
        return None


def _pass(pending, results, analyse, notify, clock, settle) -> tuple[int, bool]:
    handled = 0
    waiting = False
    for path in pending:
        age = _age(path, clock())
        if age is None:
            continue
        if age >= settle:
            handled += _handle(path, results, analyse, notify)
        else:
            waiting = True
    return handled, waiting


def serve(
    root: Path,
    analyse: Callable[[Path], dict],
    notify: Callable[[str, str], None] = show,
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
        done, waiting = _pass(pending, results, analyse, notify, clock, settle)
        handled += done
        if waiting:
            sleep(poll)
