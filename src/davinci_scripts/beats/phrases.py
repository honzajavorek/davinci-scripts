"""Group confident bars into phrases and half-phrases by the strongest changes"""

from dataclasses import dataclass

import numpy as np
import torch
import torchaudio

from davinci_scripts.beats.bars import Bars, Span

N_MELS = 64
N_FFT = 2048
HOP = 512


def _chroma(power: torch.Tensor, sr: int) -> torch.Tensor:
    """Fold FFT bins (60 Hz and up) onto the 12 pitch classes, (12, frames)"""
    freqs = torch.fft.rfftfreq(N_FFT, 1 / sr)
    keep = freqs >= 60
    midi = 69 + 12 * torch.log2(freqs[keep] / 440.0)
    pitch_class = torch.round(midi).long() % 12
    chroma = torch.zeros(12, power.shape[1])
    chroma.index_add_(0, pitch_class, power[keep])
    return chroma / chroma.sum(dim=0, keepdim=True).clamp_min(1e-9)


def _frame_features(signal: np.ndarray, sr: int) -> np.ndarray:
    """Log-mel plus chroma per STFT frame, (frames, 64 + 12)"""
    wave = torch.from_numpy(np.asarray(signal, dtype=np.float32))
    spec = torchaudio.transforms.Spectrogram(N_FFT, hop_length=HOP, power=2.0)(wave)
    mel = torchaudio.transforms.MelScale(N_MELS, sr, n_stft=N_FFT // 2 + 1)(spec)
    log_mel = torch.log(mel + 1e-6)
    return torch.cat([log_mel, _chroma(spec, sr)]).T.numpy()


def bar_features(signal: np.ndarray, sr: int, starts: np.ndarray) -> np.ndarray:
    """Mean log-mel and chroma per bar, (n_bars, 76)"""
    frames = _frame_features(signal, sr)
    starts = np.asarray(starts, dtype=float)
    if len(starts) == 0:
        return np.zeros((0, frames.shape[1]))
    step = float(np.median(np.diff(starts))) if len(starts) > 1 else 0.0
    ends = np.append(starts[1:], starts[-1] + step)
    out = np.zeros((len(starts), frames.shape[1]))
    for i, (s, e) in enumerate(zip(starts, ends, strict=True)):
        lo = min(int(s * sr / HOP), len(frames) - 1)
        hi = max(int(e * sr / HOP), lo + 1)
        out[i] = frames[lo:hi].mean(axis=0)
    return out


MIN_BARS = 8
MIN_PEAK_Z = 1.5  # a stretch whose strongest change is below this has no structure
PEAK_RADIUS = 2  # a peak is the highest change within this many bars either side
MIN_MAD = 1e-6  # exactly repeating bars have no spread, which would divide by zero
MIN_VARIATION = 0.01  # columns varying less than this share of their level are noise


@dataclass(frozen=True)
class Phrases:
    phrases: np.ndarray
    half_phrases: np.ndarray
    skipped: list[Span]
    phrase_confidence: float
    half_confidence: float


def _stretches(confident: np.ndarray) -> list[tuple[int, int]]:
    """Index ranges [i, j) of consecutive confident bars"""
    ranges: list[tuple[int, int]] = []
    start = None
    for i, ok in enumerate(confident):
        if ok and start is None:
            start = i
        elif not ok and start is not None:
            ranges.append((start, i))
            start = None
    if start is not None:
        ranges.append((start, len(confident)))
    return ranges


def _normalised(features: np.ndarray) -> np.ndarray | None:
    """Z-score each feature over the stretch, dropping columns that hardly vary

    Without this, a few loud log-mel bands would dominate the cosine distance.
    """
    level = np.abs(features.mean(axis=0))
    spread = features.std(axis=0)
    varies = spread > MIN_VARIATION * np.maximum(level, 1e-9)
    if not varies.any():
        return None
    return (features[:, varies] - features[:, varies].mean(axis=0)) / spread[varies]


def bar_changes(features: np.ndarray) -> np.ndarray | None:
    """Cosine distance between each bar and the one before it, from the second bar on"""
    normalised = _normalised(features)
    if normalised is None:
        return None
    before, after = normalised[:-1], normalised[1:]
    norms = np.linalg.norm(before, axis=1) * np.linalg.norm(after, axis=1)
    similarity = np.einsum("ij,ij->i", before, after) / np.maximum(norms, 1e-9)
    return 1 - similarity


def robust_z(values: np.ndarray) -> np.ndarray:
    """(x - median) / (1.4826 * MAD)"""
    median = np.median(values)
    mad = max(float(np.median(np.abs(values - median))), MIN_MAD)
    return (values - median) / (1.4826 * mad)


def find_peaks(z: np.ndarray) -> list[int]:
    """Bars with a positive z that is the highest within PEAK_RADIUS bars either side"""
    return [
        b
        for b in range(1, len(z))
        if z[b] > 0 and z[b] == z[max(0, b - PEAK_RADIUS) : b + PEAK_RADIUS + 1].max()
    ]


@dataclass(frozen=True)
class _Placement:
    half_offset: int  # bar position mod 4 of half-phrases
    offset: int  # bar position mod 8 of phrases
    confidence: float


def place_stretch(features: np.ndarray) -> _Placement | None:
    """Where phrases fall in one stretch of confident bars, None without structure"""
    if len(features) < MIN_BARS:
        return None
    changes = bar_changes(features)
    if changes is None:
        return None
    z = np.concatenate([[0.0], robust_z(changes)])  # bar 0 has no bar before it
    peaks = find_peaks(z)
    if not peaks or max(z[b] for b in peaks) < MIN_PEAK_Z:
        return None
    votes = np.zeros(8)
    for b in peaks:
        votes[b % 8] += z[b]
    folded = votes[:4] + votes[4:]
    half = int(np.argmax(folded))
    offset = half if votes[half] >= votes[half + 4] else half + 4
    best, second = np.sort(folded)[::-1][:2]
    return _Placement(half, offset, float((best - second) / best))


def _stretch_end(bars: Bars, j: int) -> float:
    if j < len(bars.starts):
        return float(bars.starts[j])
    step = float(np.median(np.diff(bars.starts))) if len(bars.starts) > 1 else 0.0
    return float(bars.starts[-1] + step)


def _merge_spans(spans: list[Span]) -> list[Span]:
    merged: list[Span] = []
    for start, end in sorted(spans):
        if merged and merged[-1][1] >= start:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


@dataclass
class _Found:
    phrases: list[float]
    halves: list[float]
    weights: list[tuple[float, int]]
    skipped: list[Span]


def _weighted(items: list[tuple[float, int]]) -> float:
    total = sum(w for _, w in items)
    return sum(c * w for c, w in items) / total if total else 0.0


def find_phrases(bars: Bars, features: np.ndarray) -> Phrases:
    """Find 8-bar phrases and 4-bar half-phrases within stretches of confident bars"""
    if len(features) != len(bars.starts):
        raise ValueError("features and bars differ in length")
    found = _Found([], [], [], list(bars.skipped))
    for i, j in _stretches(bars.confident):
        placement = place_stretch(features[i:j])
        times = bars.starts[i:j]
        if placement is None:
            found.skipped.append((float(bars.starts[i]), _stretch_end(bars, j)))
            continue
        found.phrases.extend(times[placement.offset :: 8].tolist())
        found.halves.extend(times[placement.half_offset :: 4].tolist())
        found.weights.append((placement.confidence, len(times)))
    confidence = _weighted(found.weights)
    return Phrases(
        np.array(sorted(found.phrases)),
        np.array(sorted(found.halves)),
        _merge_spans(found.skipped),
        confidence,
        confidence,
    )
