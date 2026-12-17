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


def _rms(signal, sr, start, length=0.05):
    chunk = signal[int(start * sr) : int((start + length) * sr)]
    return float(np.sqrt(np.mean(chunk**2)))


def test_synth_onsets_match_ground_truth():
    song = synth_song(bars=8)
    sr = song.sr
    on = np.mean([_rms(song.signal, sr, t) for t in song.beats[1:-1]])
    off = np.mean([_rms(song.signal, sr, t + 0.2) for t in song.beats[1:-1]])
    assert on > 1.5 * off


def _highband(signal, sr, start, length=0.3):
    chunk = signal[int(start * sr) : int((start + length) * sr)]
    spectrum = np.abs(np.fft.rfft(chunk))
    freqs = np.fft.rfftfreq(len(chunk), 1 / sr)
    return float(spectrum[freqs > 4000].sum())


def test_synth_crash_marks_section_starts():
    song = synth_song(bars=32, section_bars=8)
    boundary = [_highband(song.signal, song.sr, t) for t in song.section_starts[1:]]
    # a downbeat that is not a section start, offset past the hat of its own beat
    inner = [_highband(song.signal, song.sr, t) for t in song.downbeats[[4, 12, 20]]]
    assert min(boundary) > 1.5 * max(inner)
