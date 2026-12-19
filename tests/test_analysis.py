import json

import numpy as np
import pytest
from synth import fade, pad_silence, synth_noise, synth_song, write_wav

from davinci_scripts.beats.analysis import analyze_file, build_analysis
from davinci_scripts.beats.audio import SAMPLE_RATE
from davinci_scripts.beats.bars import Bars, confident_bars
from davinci_scripts.beats.detect import Detection
from davinci_scripts.beats.phrases import Phrases
from davinci_scripts.beats.sound import sounding_span, trim_detection


def test_build_analysis_shape():
    detection = Detection(
        beats=np.array([0.5, 1.0, 1.5, 2.0]),
        downbeats=np.array([0.0, 2.0]),
        downbeat_activation=np.zeros(10),
        frame_rate=50.0,
    )
    bars = Bars(
        starts=np.array([0.0, 2.0]),
        confident=np.array([True, False]),
        meter=2,
        skipped=[(2.0, 4.0)],
        confidence=0.5,
    )
    phrases = Phrases(
        phrases=np.array([0.0]),
        half_phrases=np.array([1.0]),
        skipped=[(0.5, 1.0)],
        confidence=0.75,
    )
    analysis = build_analysis(4.0, detection, bars, phrases)
    assert analysis == {
        "version": 4,
        "duration": 4.0,
        "meter": 2,
        "levels": [
            {
                "level": "beat",
                "times": [0.5, 1.0, 1.5, 2.0],
                "skipped": [],
                "confidence": 1.0,
            },
            {
                "level": "bar",
                "times": [0.0],
                "skipped": [{"start": 2.0, "end": 4.0}],
                "confidence": 0.5,
            },
            {
                "level": "half-phrase",
                "times": [1.0],
                "skipped": [{"start": 0.5, "end": 1.0}, {"start": 2.0, "end": 4.0}],
                "confidence": 0.75,
            },
            {
                "level": "phrase",
                "times": [0.0],
                "skipped": [{"start": 0.5, "end": 1.0}, {"start": 2.0, "end": 4.0}],
                "confidence": 0.75,
            },
        ],
    }
    assert json.loads(json.dumps(analysis)) == analysis


def test_analyze_noise_gives_no_bars(detector, tmp_path):
    path = tmp_path / "noise.wav"
    write_wav(path, synth_noise(20), SAMPLE_RATE)
    analysis = analyze_file(path, detector)
    levels = {level["level"]: level for level in analysis["levels"]}
    assert analysis["duration"] == pytest.approx(20.0, abs=0.01)
    assert list(levels) == ["beat", "bar", "half-phrase", "phrase"]
    assert levels["bar"]["times"] == []
    assert levels["half-phrase"]["times"] == []
    assert levels["phrase"]["times"] == []
    assert levels["bar"]["skipped"] != []


def test_analyze_song_with_odd_bar_skips_bars_only_near_it(detector, tmp_path):
    song = synth_song(bars=48, section_bars=8, odd_bars={20: 2})
    path = tmp_path / "song.wav"
    write_wav(path, song.signal, song.sr)
    analysis = analyze_file(path, detector)
    levels = {level["level"]: level for level in analysis["levels"]}
    assert levels["phrase"]["times"] != []
    odd = song.downbeats[20]
    skipped = levels["bar"]["skipped"]
    assert skipped != []
    assert all(abs(span["start"] - odd) < 10 for span in skipped)


def test_build_analysis_without_meter_or_bars():
    detection = Detection(
        beats=np.array([]),
        downbeats=np.array([]),
        downbeat_activation=np.zeros(10),
        frame_rate=50.0,
    )
    bars = Bars(
        starts=np.array([]),
        confident=np.array([], dtype=bool),
        meter=None,
        skipped=[],
        confidence=0.0,
    )
    phrases = Phrases(
        phrases=np.array([]),
        half_phrases=np.array([]),
        skipped=[],
        confidence=0.0,
    )
    analysis = build_analysis(3.0, detection, bars, phrases)
    assert analysis["meter"] is None
    assert analysis["levels"] == [
        {"level": name, "times": [], "skipped": [], "confidence": confidence}
        for name, confidence in [
            ("beat", 1.0),
            ("bar", 0.0),
            ("half-phrase", 0.0),
            ("phrase", 0.0),
        ]
    ]


def _beats_and_bars(analysis: dict) -> tuple[list[float], list[float]]:
    levels = {level["level"]: level for level in analysis["levels"]}
    return levels["beat"]["times"], levels["bar"]["times"]


def _analyze(song, tmp_path, detector) -> dict:
    path = tmp_path / "song.wav"
    write_wav(path, song.signal, song.sr)
    return analyze_file(path, detector)


def _assert_beats_match(times, song, start, end):
    expected = song.beats[(song.beats >= start) & (song.beats < end)]
    detected = np.array([t for t in times if start <= t < end])
    assert len(detected) == len(expected)
    assert np.abs(detected - expected).max() < 0.05


def test_analyze_song_with_silent_head_and_tail_marks_only_the_music(
    detector, tmp_path
):
    song = pad_silence(synth_song(bars=16), head=3.0, tail=3.0)
    beats, bars = _beats_and_bars(_analyze(song, tmp_path, detector))
    assert beats != [] and bars != []
    for times in (beats, bars):
        assert min(times) >= song.music_start - 0.05
        assert max(times) <= song.music_end - 0.05
    _assert_beats_match(beats, song, song.music_start, song.music_end - 0.05)
    assert len(bars) >= 14


def test_analyze_song_with_silent_tail_marks_nothing_after_the_music(
    detector, tmp_path
):
    song = synth_song(bars=16)
    beats, bars = _beats_and_bars(_analyze(song, tmp_path, detector))
    assert max(beats) <= song.music_end - 0.05
    assert max(bars) <= song.music_end - 0.05


def test_analyze_song_with_fades_marks_no_beats_where_it_is_quiet(detector, tmp_path):
    fade_length = 8.0
    quiet = 0.04 * fade_length  # a linear fade is below -30 dB for 3.2 % of its length
    song = pad_silence(
        fade(synth_song(bars=16), fade_in=fade_length, fade_out=fade_length),
        head=2.0,
        tail=1.0,
    )
    beats, bars = _beats_and_bars(_analyze(song, tmp_path, detector))
    for times in (beats, bars):
        assert min(times) >= song.music_start + quiet - 0.1 - 0.05
        assert max(times) <= song.music_end - 0.05
    # the beat inside the quiet start of the fade-in is gone, the later ones stay
    assert all(t > song.music_start + 0.1 for t in beats)
    _assert_beats_match(
        beats, song, song.music_start + quiet + 0.1, song.music_end - quiet - 0.1
    )


def test_analyze_song_with_half_time_section_keeps_the_bar_grid(detector, tmp_path):
    song = synth_song(bars=40, section_bars=8, half_time_bars=range(8, 32))
    # the fixture still reproduces the problem: without filling, bars are skipped there
    detection = trim_detection(
        detector(song.signal, SAMPLE_RATE), sounding_span(song.signal, SAMPLE_RATE)
    )
    raw = confident_bars(
        detection.beats,
        detection.downbeats,
        detection.downbeat_activation,
        detection.frame_rate,
        inserted=np.zeros(len(detection.downbeats), bool),
    )
    half_time = (song.downbeats[8], song.downbeats[31])
    assert any(a < half_time[1] and b > half_time[0] for a, b in raw.skipped)
    _, bars = _beats_and_bars(_analyze(song, tmp_path, detector))
    # the detector reports half the tempo there; yet every true bar start has a bar within 0.05 s, section included
    for downbeat in song.downbeats[:40]:
        assert min(abs(t - downbeat) for t in bars) < 0.05, downbeat


def test_analyze_song_without_half_time_has_all_bars(detector, tmp_path):
    song = synth_song(bars=40, section_bars=8)
    _, bars = _beats_and_bars(_analyze(song, tmp_path, detector))
    for downbeat in song.downbeats[:40]:
        assert min(abs(t - downbeat) for t in bars) < 0.05, downbeat


def _stub_detector(beats, downbeats, activation):
    def detect(signal, sr):
        return Detection(beats, downbeats, activation, 50.0)

    return detect


def test_analyze_file_splits_a_doubled_bar_without_activation(tmp_path):
    song = synth_song(bars=16)  # real audio, so the sound span covers the beats
    path = tmp_path / "song.wav"
    write_wav(path, song.signal, song.sr)
    beats = song.beats[:48]  # 12 bars of 4 beats, 0.5 s apart
    downbeats = np.array([b for i, b in enumerate(beats) if i % 4 == 0 and i != 20])
    activation = np.zeros(int(len(song.signal) / song.sr * 50) + 10)
    for t in downbeats:
        activation[round(t * 50)] = 0.9  # none at the middle of the doubled bar
    analysis = analyze_file(path, _stub_detector(beats, downbeats, activation))
    bars = next(lvl for lvl in analysis["levels"] if lvl["level"] == "bar")
    assert bars["times"] == pytest.approx(list(beats[::4]), abs=0.001)
    assert bars["skipped"] == []
    assert analysis["levels"][0]["times"] == pytest.approx(list(beats), abs=0.001)
