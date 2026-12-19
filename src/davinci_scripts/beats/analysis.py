"""Turn detected beats, bars and phrases into the analysis JSON"""

from dataclasses import replace
from pathlib import Path

from davinci_scripts.beats.audio import SAMPLE_RATE, load_audio
from davinci_scripts.beats.bars import Bars, Span, confident_bars
from davinci_scripts.beats.detect import Detection, Detector
from davinci_scripts.beats.halftime import fill_half_time
from davinci_scripts.beats.phrases import Phrases, bar_features, find_phrases
from davinci_scripts.beats.sound import sounding_span, trim_detection

ANALYSIS_VERSION = 3


def _spans(spans: list[Span]) -> list[dict]:
    return [{"start": float(start), "end": float(end)} for start, end in spans]


def _level(name: str, times, skipped: list[Span], confidence: float) -> dict:
    return {
        "level": name,
        "times": [float(t) for t in times],
        "skipped": _spans(skipped),
        "confidence": float(confidence),
    }


def build_analysis(
    duration: float, detection: Detection, bars: Bars, phrases: Phrases
) -> dict:
    """Assemble the analysis dict; pure, so it can be tested without audio"""
    return {
        "version": ANALYSIS_VERSION,
        "duration": float(duration),
        "meter": bars.meter,
        "levels": [
            _level("beat", detection.beats, [], 1.0),
            _level("bar", bars.starts[bars.confident], bars.skipped, bars.confidence),
            _level(
                "half-phrase",
                phrases.half_phrases,
                phrases.skipped,
                phrases.half_confidence,
            ),
            _level(
                "phrase", phrases.phrases, phrases.skipped, phrases.phrase_confidence
            ),
        ],
    }


def analyze_file(path: Path, detector: Detector) -> dict:
    """Decode the audio of a file and run the whole analysis on it"""
    signal = load_audio(Path(path))
    detection = trim_detection(
        detector(signal, SAMPLE_RATE), sounding_span(signal, SAMPLE_RATE)
    )
    beats, downbeats, inserted = fill_half_time(detection.beats, detection.downbeats)
    detection = replace(detection, beats=beats, downbeats=downbeats)
    bars = confident_bars(
        detection.beats,
        detection.downbeats,
        detection.downbeat_activation,
        detection.frame_rate,
        inserted=inserted,
    )
    features = bar_features(signal, SAMPLE_RATE, bars.starts)
    phrases = find_phrases(bars, features)
    return build_analysis(len(signal) / SAMPLE_RATE, detection, bars, phrases)
