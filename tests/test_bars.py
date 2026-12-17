import numpy as np
from synth import synth_song

from davinci_scripts.beats.bars import confident_bars

FPS = 50.0


def _activation(song, weak=(), seconds=None):
    n = int((seconds or len(song.signal) / song.sr) * FPS) + 10
    act = np.zeros(n)
    for i, t in enumerate(song.downbeats):
        act[round(t * FPS)] = 0.2 if i in weak else 0.9
    return act


def _run(song, **kw):
    return confident_bars(song.beats, song.downbeats, _activation(song, **kw), FPS)


def test_steady_song_all_confident():
    bars = _run(synth_song(bars=32))
    assert bars.meter == 4
    assert bars.confident.all() and len(bars.starts) == 32
    assert bars.skipped == []
    assert bars.confidence == 1.0


def test_3_4_meter():
    bars = _run(synth_song(beats_per_bar=3, bars=24))
    assert bars.meter == 3
    assert bars.confident.all()


def test_odd_bar_skipped_only_locally():
    bars = _run(synth_song(bars=32, odd_bars={12: 2}))
    assert list(np.flatnonzero(~bars.confident)) == [12]
    assert bars.skipped == [(bars.starts[12], bars.starts[13])]


def test_pickup_not_a_bar():
    song = synth_song(bars=16, pickup_beats=1)
    bars = _run(song)
    assert bars.starts[0] == song.downbeats[0]
    assert bars.starts[0] > song.beats[0]
    assert bars.confident.all()


def test_weak_activation_skipped():
    bars = _run(synth_song(bars=16), weak={5, 6})
    assert list(np.flatnonzero(~bars.confident)) == [5, 6]
    assert bars.skipped == [(bars.starts[5], bars.starts[7])]


def test_no_downbeats():
    bars = confident_bars(np.array([0.5, 1.0]), np.array([]), np.zeros(10), FPS)
    assert len(bars.starts) == 0
    assert bars.meter is None
    assert bars.confidence == 0.0
