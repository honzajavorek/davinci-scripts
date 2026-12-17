import numpy as np
from synth import synth_song


def _matches(est, ref, tol) -> int:
    free = list(est)
    hits = 0
    for r in ref:
        close = [e for e in free if abs(e - r) <= tol]
        if close:
            free.remove(min(close, key=lambda e: abs(e - r)))
            hits += 1
    return hits


def f_measure(est, ref, tol=0.07) -> float:
    """Standard beat F-measure with a one-to-one match within `tol` seconds"""
    hits = _matches(np.asarray(est), np.asarray(ref), tol)
    if hits == 0:
        return 0.0
    precision, recall = hits / len(est), hits / len(ref)
    return 2 * precision * recall / (precision + recall)


def test_detect_4_4(detector):
    song = synth_song(bpm=120, beats_per_bar=4, bars=24)
    d = detector(song.signal, song.sr)
    assert f_measure(d.beats, song.beats) >= 0.9
    assert f_measure(d.downbeats, song.downbeats) >= 0.9


def test_detect_3_4(detector):
    song = synth_song(bpm=100, beats_per_bar=3, bars=24)
    d = detector(song.signal, song.sr)
    assert f_measure(d.downbeats, song.downbeats) >= 0.9


def test_activation_shape(detector):
    song = synth_song(bars=8)
    d = detector(song.signal, song.sr)
    assert (
        abs(len(d.downbeat_activation) / d.frame_rate - len(song.signal) / song.sr)
        < 0.1
    )


def test_downbeat_activation_peaks_at_downbeats(detector):
    song = synth_song(bpm=120, beats_per_bar=4, bars=24)
    act = detector(song.signal, song.sr).downbeat_activation
    assert act.min() >= 0 and act.max() <= 1
    frames = np.round(song.downbeats * 50).astype(int)
    mask = np.zeros(len(act), dtype=bool)
    mask[frames[frames < len(act)]] = True
    assert act[mask].mean() > act[~mask].mean()
