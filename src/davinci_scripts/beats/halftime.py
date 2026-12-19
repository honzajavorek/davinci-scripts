"""Fill sections where the beat finder reports half the track's tempo"""

from itertools import pairwise

import numpy as np

from davinci_scripts.beats.bars import bar_ends, beat_counts, usual_count

GAP_RANGE = (1.75, 2.3)  # a gap this many beat intervals long is a skipped beat


def _fill_gaps(beats: np.ndarray) -> np.ndarray:
    """Add a beat in the middle of each gap that is about two beat intervals"""
    interval = float(np.median(np.diff(beats)))
    filled = [beats[0]]
    for before, after in pairwise(beats):
        if GAP_RANGE[0] <= (after - before) / interval <= GAP_RANGE[1]:
            filled.append((before + after) / 2)
        filled.append(after)
    return np.array(filled)


def fill_half_time(
    beats: np.ndarray, downbeats: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Fill skipped beats and the downbeats of bars that hold twice the usual beats

    Returns the filled beats, the filled downbeats and a flag per downbeat for the
    ones inserted.
    """
    beats = np.asarray(beats, dtype=float)
    downbeats = np.asarray(downbeats, dtype=float)
    if len(beats) < 2:
        return beats, downbeats, np.zeros(len(downbeats), dtype=bool)
    filled_beats = _fill_gaps(beats)
    if len(downbeats) == 0:
        return filled_beats, downbeats, np.zeros(0, dtype=bool)
    ends = bar_ends(downbeats, filled_beats)
    counts = beat_counts(downbeats, ends, filled_beats)
    usual = usual_count(counts)
    new_downbeats: list[float] = []
    inserted: list[bool] = []
    for start, end, count in zip(downbeats, ends, counts):
        new_downbeats.append(start)
        inserted.append(False)
        if usual > 0 and count == 2 * usual:
            inside = filled_beats[(filled_beats >= start) & (filled_beats < end)]
            new_downbeats.append(inside[usual])
            inserted.append(True)
    return filled_beats, np.array(new_downbeats), np.array(inserted, dtype=bool)
