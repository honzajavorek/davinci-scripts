import numpy as np
import pytest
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
    assert len(bars.starts) == 16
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


def _spikes(frames, value=0.9, n=2000):
    act = np.zeros(n)
    act[frames] = value
    return act


def test_wrong_beat_count_alone_is_skipped():
    song = synth_song(bars=16)
    beats = np.delete(song.beats, 4 * 10 + 2)  # a dropped beat in bar 10
    bars = confident_bars(beats, song.downbeats, _activation(song), FPS)
    assert list(np.flatnonzero(~bars.confident)) == [10]


def test_wrong_length_alone_is_skipped():
    song = synth_song(bars=16)
    downbeats = song.downbeats.copy()
    downbeats[10] -= 0.25  # same beat counts, bars 9 and 10 are 12.5 % off
    act = _spikes(np.round(downbeats * FPS).astype(int))
    bars = confident_bars(song.beats, downbeats, act, FPS)
    assert list(np.flatnonzero(~bars.confident)) == [9, 10]
    assert bars.skipped == [(downbeats[9], downbeats[11])]


@pytest.mark.parametrize(("offset", "expected"), [(2, True), (3, False)])
def test_activation_window(offset, expected):
    song = synth_song(bars=16)
    act = _spikes(np.round(song.downbeats * FPS).astype(int) + offset)
    bars = confident_bars(song.beats, song.downbeats, act, FPS)
    assert bars.confident.all() == expected
    assert bars.confident.any() == expected


def test_truncated_final_bar_skipped():
    song = synth_song(bars=8)
    bars = confident_bars(song.beats[:-3], song.downbeats, _activation(song), FPS)
    assert list(np.flatnonzero(~bars.confident)) == [7]
    assert bars.skipped == [(song.downbeats[7], song.downbeats[7] + 2.0)]


def test_downbeats_without_beats_fail():
    with pytest.raises(ValueError):
        confident_bars(np.array([]), np.array([1.0]), np.zeros(100), FPS)


def test_one_beat_per_bar_has_no_confident_bars():
    beats = downbeats = np.arange(0.0, 5.0, 0.5)  # every beat is a downbeat
    act = _spikes(np.round(downbeats * FPS).astype(int))
    bars = confident_bars(beats, downbeats, act, FPS)
    assert bars.meter is None
    assert not bars.confident.any()
    assert bars.confidence == 0.0
    assert bars.skipped == [(0.0, 5.0)]
