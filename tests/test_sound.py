import numpy as np
import pytest

from davinci_scripts.beats.detect import Detection
from davinci_scripts.beats.sound import EDGE, sounding_span, trim_detection

SR = 1000


def tone(seconds: float, amplitude: float = 1.0) -> np.ndarray:
    t = np.arange(int(seconds * SR)) / SR
    return (amplitude * np.sin(2 * np.pi * 50 * t)).astype(np.float32)


def silence(seconds: float) -> np.ndarray:
    return np.zeros(int(seconds * SR), dtype=np.float32)


def test_span_of_signal_without_silence_is_all_of_it():
    assert sounding_span(tone(5), SR) == (0.0, 5.0)


def test_span_excludes_digital_silence_head_and_tail():
    signal = np.concatenate([silence(2), tone(5), silence(3)])
    assert sounding_span(signal, SR) == pytest.approx((2.0, 7.0))


def test_span_excludes_quiet_fade_in_head_and_fade_out_tail():
    ramp = np.linspace(0, 1, 4 * SR, dtype=np.float32)
    signal = np.concatenate([tone(4) * ramp, tone(6), tone(4) * ramp[::-1]])
    start, end = sounding_span(signal, SR)
    # -30 dB is 3.2 % of the level, reached 0.13 s into a 4 s linear fade
    assert 0.1 <= start <= 0.2
    assert 13.8 <= end <= 13.9


def test_span_keeps_silence_in_the_middle():
    signal = np.concatenate([tone(3), silence(2), tone(3)])
    assert sounding_span(signal, SR) == pytest.approx((0.0, 8.0))


def test_span_ignores_a_short_last_partial_window():
    signal = np.concatenate([tone(2), tone(0.04)])
    assert sounding_span(signal, SR) == pytest.approx((0.0, 2.04))


@pytest.mark.parametrize("signal", [silence(3), np.array([], dtype=np.float32)])
def test_span_of_silent_signal_raises(signal):
    with pytest.raises(ValueError, match="The clip is silent"):
        sounding_span(signal, SR)


def detection(beats, downbeats):
    return Detection(
        beats=np.array(beats, dtype=float),
        downbeats=np.array(downbeats, dtype=float),
        downbeat_activation=np.ones(10),
        frame_rate=50.0,
    )


def test_trim_keeps_only_times_within_the_span():
    original = detection([0.0, 1.0, 2.0, 3.0, 4.0, 5.0], [1.0, 5.0])
    trimmed = trim_detection(original, (1.0, 4.0))
    assert trimmed.beats.tolist() == [1.0, 2.0, 3.0]
    assert trimmed.downbeats.tolist() == [1.0]
    assert trimmed.downbeat_activation is original.downbeat_activation
    assert trimmed.frame_rate == 50.0


def test_trim_edges_have_a_margin():
    margin = EDGE
    original = detection(
        [1.0 - margin - 0.01, 1.0 - margin, 4.0 - margin, 4.0 - margin + 0.01],
        [],
    )
    trimmed = trim_detection(original, (1.0, 4.0))
    assert trimmed.beats.tolist() == [1.0 - margin, 4.0 - margin]


def test_trim_nothing_inside_gives_empty_detection():
    trimmed = trim_detection(detection([0.5], [0.5]), (2.0, 3.0))
    assert trimmed.beats.tolist() == []
    assert trimmed.downbeats.tolist() == []


def test_span_of_mostly_silent_clip_covers_the_short_sound():
    signal = np.concatenate([silence(30), tone(2), silence(28)])
    assert sounding_span(signal, SR) == pytest.approx((30.0, 32.0))
