import json

import numpy as np
import pytest
from synth import synth_noise, write_wav

from davinci_scripts.beats.analysis import analyze_file, build_analysis
from davinci_scripts.beats.audio import SAMPLE_RATE
from davinci_scripts.beats.bars import Bars
from davinci_scripts.beats.detect import Detection
from davinci_scripts.beats.phrases import Phrases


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
        skipped=[(0.5, 1.0), (2.0, 4.0)],
        phrase_confidence=0.75,
        half_confidence=0.25,
    )
    analysis = build_analysis(4.0, detection, bars, phrases)
    assert analysis == {
        "version": 1,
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
                "confidence": 0.25,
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
        phrase_confidence=0.0,
        half_confidence=0.0,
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
