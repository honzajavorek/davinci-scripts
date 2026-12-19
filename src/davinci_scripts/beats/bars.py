"""Pick the bars whose downbeats can be trusted"""

from collections import Counter
from dataclasses import dataclass

import numpy as np

Span = tuple[float, float]

LENGTH_TOLERANCE = 0.10
NEIGHBOURS = 8
MIN_METER = 2  # a bar has at least two beats; fewer means no real bars
MIN_ACTIVATION = 0.5
ACTIVATION_WINDOW = 2  # frames either side of the bar start


@dataclass(frozen=True)
class Bars:
    starts: np.ndarray
    confident: np.ndarray
    meter: int | None
    skipped: list[Span]
    confidence: float


def bar_ends(starts: np.ndarray, beats: np.ndarray) -> np.ndarray:
    """End of each bar; the last one ends one beat after its last beat"""
    last_beats = beats[beats >= starts[-1]]
    if len(last_beats) > 1:
        step = float(np.median(np.diff(beats)))
        tail = last_beats[-1] + step
    else:
        tail = (
            starts[-1] + float(np.median(np.diff(starts)))
            if len(starts) > 1
            else np.inf
        )
    return np.append(starts[1:], tail)


def beat_counts(starts: np.ndarray, ends: np.ndarray, beats: np.ndarray) -> np.ndarray:
    return np.array([np.sum((beats >= s) & (beats < e)) for s, e in zip(starts, ends)])


def usual_count(counts: np.ndarray) -> int:
    """The most common beat count per bar; a tie goes to the smaller count"""
    tally = Counter(counts.tolist())
    return min(tally, key=lambda count: (-tally[count], count))


def _length_ok(lengths: np.ndarray) -> np.ndarray:
    ok = np.zeros(len(lengths), dtype=bool)
    half = NEIGHBOURS // 2
    for i, length in enumerate(lengths):
        lo = max(0, min(i - half, len(lengths) - NEIGHBOURS))
        reference = np.median(lengths[lo : lo + NEIGHBOURS])
        ok[i] = abs(length - reference) <= LENGTH_TOLERANCE * reference
    return ok


def _activation_ok(
    starts: np.ndarray, activation: np.ndarray, frame_rate: float
) -> np.ndarray:
    ok = np.zeros(len(starts), dtype=bool)
    for i, start in enumerate(starts):
        centre = round(start * frame_rate)
        window = activation[
            max(0, centre - ACTIVATION_WINDOW) : centre + ACTIVATION_WINDOW + 1
        ]
        ok[i] = len(window) > 0 and window.max() >= MIN_ACTIVATION
    return ok


def _merge_skipped(
    starts: np.ndarray, ends: np.ndarray, confident: np.ndarray
) -> list[Span]:
    spans: list[Span] = []
    for start, end, ok in zip(starts, ends, confident):
        if ok:
            continue
        if spans and spans[-1][1] == start:
            spans[-1] = (spans[-1][0], float(end))
        else:
            spans.append((float(start), float(end)))
    return spans


def confident_bars(
    beats: np.ndarray,
    downbeats: np.ndarray,
    downbeat_activation: np.ndarray,
    frame_rate: float,
    inserted: np.ndarray,
) -> Bars:
    """Flag each bar as confident or not; a pickup before the first downbeat is no bar

    `inserted` flags the downbeats that were added, not detected: they have no activation to check.
    """
    starts = np.asarray(downbeats, dtype=float)
    if len(inserted) != len(starts):
        raise ValueError("one inserted flag per downbeat")
    if len(starts) == 0:
        return Bars(starts, np.zeros(0, dtype=bool), None, [], 0.0)
    beats = np.asarray(beats, dtype=float)
    if len(beats) == 0:
        raise ValueError("downbeats without any beats")
    ends = bar_ends(starts, beats)
    counts = beat_counts(starts, ends, beats)
    meter = usual_count(counts)
    confident = (
        (counts == meter)
        & (meter >= MIN_METER)
        & _length_ok(ends - starts)
        & (_activation_ok(starts, downbeat_activation, frame_rate) | inserted)
    )
    return Bars(
        starts,
        confident,
        int(meter) if meter >= MIN_METER else None,
        _merge_skipped(starts, ends, confident),
        float(confident.mean()),
    )
