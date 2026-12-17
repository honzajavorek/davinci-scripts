"""Group confident bars into phrases and half-phrases by structural novelty"""

from dataclasses import dataclass

import numpy as np
import torch
import torchaudio

from davinci_scripts.beats.bars import Bars, Span

N_MELS = 64
N_FFT = 2048
HOP = 512
WINDOW_BARS = 4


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


MIN_BARS_8 = 16
MIN_BARS_4 = 8
THRESHOLD = 1.0  # z-score gap that counts as structure
NOVELTY_FLOOR = 0.02  # cosine distances below this spread are noise
CONFIDENCE_SCALE = 2.0


@dataclass(frozen=True)
class Phrases:
    phrases: np.ndarray
    half_phrases: np.ndarray
    skipped: list[Span]
    phrase_confidence: float
    half_confidence: float


@dataclass(frozen=True)
class _Grouping:
    offset: int
    score: float
    group: int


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


def _cosine_distance(a: np.ndarray, b: np.ndarray) -> float:
    return float(1 - a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


def novelty(features: np.ndarray) -> np.ndarray:
    """Z-scored change between the 4 bars before and after each bar, NaN at the edges"""
    n = len(features)
    out = np.full(n, np.nan)
    for b in range(WINDOW_BARS, n - WINDOW_BARS + 1):
        before = features[b - WINDOW_BARS : b].mean(axis=0)
        after = features[b : b + WINDOW_BARS].mean(axis=0)
        out[b] = _cosine_distance(before, after)
    valid = ~np.isnan(out)
    if not valid.any():
        return out
    spread = max(float(out[valid].std()), NOVELTY_FLOOR)
    return (out - out[valid].mean()) / spread


def offset_score(z: np.ndarray, group: int, offset: int) -> float:
    """Mean novelty on bars at `offset` (mod group) minus the mean elsewhere"""
    valid = ~np.isnan(z)
    on = valid & (np.arange(len(z)) % group == offset)
    if not on.any() or on.sum() == valid.sum():
        return -np.inf
    return float(z[on].mean() - z[valid & ~on].mean())


def _best_offset(z: np.ndarray, group: int) -> tuple[int, float]:
    scores = [offset_score(z, group, o) for o in range(group)]
    best = int(np.argmax(scores))
    return best, scores[best]


def _eight_bar(z: np.ndarray) -> _Grouping | None:
    """Offset of 8-bar phrases; the half-way point must be clearly quieter"""
    offset, score = _best_offset(z, 8)
    middle = offset_score(z, 8, (offset + 4) % 8)
    if score >= THRESHOLD and score - middle >= THRESHOLD:
        return _Grouping(offset, score, 8)
    return None


def _four_bar(z: np.ndarray) -> _Grouping | None:
    offset, score = _best_offset(z, 4)
    return _Grouping(offset, score, 4) if score >= THRESHOLD else None


def group_stretch(features: np.ndarray) -> _Grouping | None:
    """Pick 8-bar or else 4-bar grouping for one stretch of confident bars"""
    n = len(features)
    if n < MIN_BARS_4:
        return None
    z = novelty(features)
    if n >= MIN_BARS_8:
        grouping = _eight_bar(z)
        if grouping:
            return grouping
    return _four_bar(z)


def confidence(score: float) -> float:
    """Squash a score to 0-1"""
    return float(1 - np.exp(-max(score, 0.0) / CONFIDENCE_SCALE))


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
    phrase_weights: list[tuple[float, int]]
    half_weights: list[tuple[float, int]]
    skipped: list[Span]


def _weighted(items: list[tuple[float, int]]) -> float:
    total = sum(w for _, w in items)
    return sum(c * w for c, w in items) / total if total else 0.0


def _place(found: _Found, times: np.ndarray, grouping: _Grouping) -> None:
    weight = len(times)
    conf = confidence(grouping.score)
    on = times[grouping.offset :: grouping.group]
    if grouping.group == 8:
        found.phrases.extend(on.tolist())
        found.halves.extend(times[(grouping.offset + 4) % 8 :: 8].tolist())
        found.phrase_weights.append((conf, weight))
    else:
        found.halves.extend(on.tolist())
    found.half_weights.append((conf, weight))


def find_phrases(bars: Bars, features: np.ndarray) -> Phrases:
    """Find 8-bar phrases and 4-bar half-phrases within stretches of confident bars"""
    if len(features) != len(bars.starts):
        raise ValueError("features and bars differ in length")
    found = _Found([], [], [], [], list(bars.skipped))
    for i, j in _stretches(bars.confident):
        grouping = group_stretch(features[i:j])
        if grouping is None:
            found.skipped.append((float(bars.starts[i]), _stretch_end(bars, j)))
        else:
            _place(found, bars.starts[i:j], grouping)
    return Phrases(
        np.array(sorted(found.phrases)),
        np.array(sorted(found.halves)),
        _merge_spans(found.skipped),
        _weighted(found.phrase_weights),
        _weighted(found.half_weights),
    )
