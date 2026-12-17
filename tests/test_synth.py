import numpy as np
from synth import synth_noise, synth_song


def test_synth_ground_truth_4_4():
    song = synth_song(bpm=120, beats_per_bar=4, bars=8)
    assert len(song.beats) == 32 and len(song.downbeats) == 8
    assert np.allclose(np.diff(song.beats), 0.5)
    assert len(song.signal) >= song.beats[-1] * song.sr


def test_synth_pickup_and_odd_bar():
    song = synth_song(bpm=120, beats_per_bar=4, bars=8, pickup_beats=1, odd_bars={4: 2})
    assert song.beats[0] < song.downbeats[0]  # pickup beat before bar 1
    bar_beats = np.diff(np.searchsorted(song.beats, song.downbeats))
    assert bar_beats[4] == 2


def test_synth_sections():
    song = synth_song(bars=32, section_bars=8)
    assert np.allclose(song.section_starts, song.downbeats[[0, 8, 16, 24]])


def test_synth_signal_is_audible_and_bounded():
    song = synth_song(bars=4)
    assert song.signal.dtype == np.float32
    assert 0.3 < np.abs(song.signal).max() <= 1.0


def test_synth_is_deterministic():
    assert np.array_equal(synth_song(bars=2).signal, synth_song(bars=2).signal)


def test_synth_noise():
    noise = synth_noise(2.0, sr=8000)
    assert len(noise) == 16000 and noise.dtype == np.float32
