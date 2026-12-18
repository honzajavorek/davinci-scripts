"""Find where a clip sounds and drop detections where it is silent"""

import numpy as np

from davinci_scripts.beats.bars import Span
from davinci_scripts.beats.detect import Detection

WINDOW = 0.1  # seconds
REFERENCE_PERCENTILE = 95
QUIET_DB = -30  # below this, relative to the reference level, a window is quiet
EDGE = 0.05  # tolerance in seconds at each edge of the sounding span


def _window_rms(signal: np.ndarray, size: int) -> np.ndarray:
    edges = np.arange(0, len(signal), size)
    return np.array(
        [np.sqrt(np.mean(signal[i : i + size].astype(float) ** 2)) for i in edges]
    )


def sounding_span(signal: np.ndarray, sr: int) -> Span:
    """Start and end in seconds of the first to the last window that sounds"""
    if len(signal) == 0:
        raise ValueError("The clip is silent")
    size = round(WINDOW * sr)
    rms = _window_rms(signal, size)
    # a sound under 5 % of the clip has no level at the percentile
    reference = float(np.percentile(rms, REFERENCE_PERCENTILE)) or float(rms.max())
    if reference == 0.0:
        raise ValueError("The clip is silent")
    sounding = np.flatnonzero(rms >= reference * 10 ** (QUIET_DB / 20))
    return (
        float(sounding[0] * size / sr),
        float(min((sounding[-1] + 1) * size, len(signal)) / sr),
    )


def trim_detection(detection: Detection, span: Span) -> Detection:
    """Keep only the beats and downbeats that fall within the sounding span"""
    start, end = span

    def within(times: np.ndarray) -> np.ndarray:
        return times[(times >= start - EDGE) & (times <= end - EDGE)]

    return Detection(
        within(detection.beats),
        within(detection.downbeats),
        detection.downbeat_activation,
        detection.frame_rate,
    )
