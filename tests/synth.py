"""Synthetic songs with known beats, for testing beat tracking"""

import wave
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# Chord progressions as lists of MIDI root notes, one per bar, cycled
PROGRESSIONS = [[57, 53, 48, 55], [62, 58, 53, 60], [55, 60, 57, 52]]


@dataclass
class SynthSong:
    signal: np.ndarray
    sr: int
    beats: np.ndarray
    downbeats: np.ndarray
    section_starts: np.ndarray
    music_start: float = 0.0  # where the sound starts, seconds
    music_end: float = 0.0  # where the sound stops, seconds


def _hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def _add(signal: np.ndarray, start: float, sound: np.ndarray, sr: int) -> None:
    i = round(start * sr)
    end = min(len(signal), i + len(sound))
    if end > i:
        signal[i:end] += sound[: end - i]


def _t(seconds: float, sr: int) -> np.ndarray:
    return np.arange(int(seconds * sr)) / sr


def _kick(sr: int) -> np.ndarray:
    t = _t(0.25, sr)
    phase = 2 * np.pi * (50 * t + 90 * (1 - np.exp(-t * 30)) / 30)
    return (np.sin(phase) * np.exp(-t * 14)).astype(np.float32)


def _noise(seconds: float, sr: int, rng: np.random.Generator) -> np.ndarray:
    return rng.standard_normal(int(seconds * sr)).astype(np.float32)


def _highpass(x: np.ndarray, alpha: float = 0.9) -> np.ndarray:
    return np.concatenate([[0], np.diff(x)]) * alpha + x * (1 - alpha)


def _snare(sr: int, rng: np.random.Generator) -> np.ndarray:
    t = _t(0.2, sr)
    tone = np.sin(2 * np.pi * 190 * t) * np.exp(-t * 30)
    hiss = _highpass(_noise(0.2, sr, rng)) * np.exp(-t * 22)
    return (0.5 * tone + 0.5 * hiss).astype(np.float32)


def _hat(sr: int, rng: np.random.Generator) -> np.ndarray:
    t = _t(0.05, sr)
    return (_highpass(_noise(0.05, sr, rng), 1.0) * np.exp(-t * 90)).astype(np.float32)


def _crash(sr: int, rng: np.random.Generator) -> np.ndarray:
    t = _t(1.2, sr)
    return (_highpass(_noise(1.2, sr, rng), 1.0) * np.exp(-t * 3.5)).astype(np.float32)


def _bass(midi: float, seconds: float, sr: int) -> np.ndarray:
    t = _t(seconds, sr)
    env = np.minimum(1, t * 200) * np.exp(-t * 0.8)
    return (np.sin(2 * np.pi * _hz(midi - 24) * t) * env).astype(np.float32)


def _chord(root: int, seconds: float, sr: int, bright: bool) -> np.ndarray:
    t = _t(seconds, sr)
    env = np.minimum(1, t * 20) * np.minimum(1, (seconds - t) * 20)
    out = np.zeros_like(t)
    for interval in (0, 4, 7, 12):
        f = _hz(root + interval)
        out += np.sin(2 * np.pi * f * t)
        if bright:
            out += 0.5 * np.sin(2 * np.pi * 2 * f * t) + 0.3 * np.sin(
                2 * np.pi * 3 * f * t
            )
    return (out * env / 4).astype(np.float32)


def _lead(midi: float, seconds: float, sr: int) -> np.ndarray:
    t = _t(seconds, sr)
    env = np.minimum(1, t * 100) * np.exp(-t * 3)
    return (np.sin(2 * np.pi * _hz(midi + 12) * t) * env).astype(np.float32)


def _bar_layout(
    bars: int, beats_per_bar: int, odd_bars: dict[int, int] | None
) -> list[int]:
    odd = odd_bars or {}
    return [odd.get(i, beats_per_bar) for i in range(bars)]


@dataclass
class _Drums:
    kick: np.ndarray
    snare: np.ndarray
    hat: np.ndarray
    crash: np.ndarray


@dataclass
class _Plan:
    """How a song's bars are laid out in sections, and which bars are busier"""

    bars: int
    section_bars: int | None = None
    intro_bars: int = 0
    half_time_bars: range | None = None
    section_starts: list[int] | None = None  # bars after the intro, uneven sections
    busy_bars: frozenset[int] = frozenset()  # a snare fill in the bar
    busy_groups: frozenset[tuple[int, int]] = frozenset()  # (section, 4-bar group)
    subtle: bool = False  # sections differ by their chord only, in a steady chord


def _section_position(plan: _Plan, bar: int) -> tuple[int, int]:
    """Section number and the bar's index in it, `bar` counted after the intro"""
    if plan.section_starts:
        section = bisect_right(plan.section_starts, bar) - 1
        return section, bar - plan.section_starts[section]
    if plan.section_bars:
        return bar // plan.section_bars, bar % plan.section_bars
    return 0, bar


def _root(plan: _Plan, section: int, in_section: int, bar: int) -> int:
    progression = PROGRESSIONS[section % len(PROGRESSIONS)]
    if plan.subtle:  # one chord for the whole section
        return progression[0] + section
    if plan.section_starts:
        return progression[in_section % len(progression)]
    return progression[(bar % (plan.section_bars or plan.bars)) % len(progression)]


def _render_extras(
    signal: np.ndarray,
    sr: int,
    beat: float,
    start: int,
    n: int,
    drums: _Drums,
    fill: bool,
    dense_hats: bool,
) -> None:
    for k in range(n * 2):
        if fill:  # a snare fill over the second half of the bar
            _add(signal, (start + n / 2 + k * 0.25) * beat, 0.3 * drums.snare, sr)
        if dense_hats:  # a denser hat pattern for the 4-bar group
            _add(signal, (start + k * 0.5) * beat, 0.3 * drums.hat, sr)


def _render_bar(
    signal: np.ndarray,
    sr: int,
    beat: float,
    start: int,
    n: int,
    bar: int,
    plan: _Plan,
    drums: _Drums,
) -> None:
    bar_t = start * beat
    if bar < plan.intro_bars:  # intro: drums only
        _render_drums(signal, sr, beat, start, n, drums)
        return
    bar -= plan.intro_bars
    section, in_section = _section_position(plan, bar)
    bright = section % 2 == 1 and not plan.subtle
    root = _root(plan, section, in_section, bar)
    half_time = plan.half_time_bars is not None and bar + plan.intro_bars in (
        plan.half_time_bars
    )
    parts = 2 if half_time else 1  # half-time: stabs every other beat, not every bar
    for k in range(parts):
        part_t = bar_t + k * n * beat / parts
        _add(signal, part_t, 0.5 * _chord(root, n * beat / parts, sr, bright), sr)
        _add(signal, part_t, 0.8 * _bass(root, n * beat / parts, sr), sr)
    if (plan.section_starts or plan.section_bars) and in_section == 0:
        _add(signal, bar_t, 0.5 * drums.crash, sr)
    if bright:
        _add(signal, bar_t, 0.3 * _lead(root, n * beat, sr), sr)
    _render_drums(signal, sr, beat, start, n, drums, half_time)
    fill = bar + plan.intro_bars in plan.busy_bars
    dense_hats = (section, in_section // 4) in plan.busy_groups
    _render_extras(signal, sr, beat, start, n, drums, fill, dense_hats)


def _render_drums(
    signal: np.ndarray,
    sr: int,
    beat: float,
    start: int,
    n: int,
    drums: _Drums,
    half_time: bool = False,
) -> None:
    if half_time:  # kick on 1, snare on 3, no hats: feels like half the tempo
        _add(signal, start * beat, drums.kick, sr)
        _add(signal, (start + n // 2) * beat, 0.8 * drums.snare, sr)
        return
    for k in range(n):
        t = (start + k) * beat
        strong = k == 0 or (k == 2 and n == 4)
        _add(signal, t, drums.kick if strong else 0.8 * drums.snare, sr)
        _add(signal, t, 0.25 * drums.hat, sr)
        _add(signal, t + beat / 2, 0.2 * drums.hat, sr)


def synth_song(
    bpm: float = 120.0,
    beats_per_bar: int = 4,
    bars: int = 32,
    sr: int = 22050,
    section_bars: int | None = None,
    pickup_beats: int = 0,
    odd_bars: dict[int, int] | None = None,
    intro_bars: int = 0,
    half_time_bars: range | None = None,
    section_lengths: list[int] | None = None,
    busy_fraction: float = 0.0,
    fill_fraction: float = 0.0,
    subtle_sections: bool = False,
    seed: int = 0,
) -> SynthSong:
    """Render a drum, bass and chord song and return it with its ground truth"""
    rng = np.random.default_rng(seed)
    beat = 60.0 / bpm
    layout = _bar_layout(bars, beats_per_bar, odd_bars)
    total_beats = pickup_beats + sum(layout)
    signal = np.zeros(int((total_beats * beat + 2.0) * sr), dtype=np.float32)

    beats = np.arange(total_beats) * beat
    bar_starts = pickup_beats + np.concatenate([[0], np.cumsum(layout)[:-1]])
    downbeats = bar_starts * beat
    section_bar_starts = (
        list(np.cumsum([0, *section_lengths[:-1]])) if section_lengths else None
    )
    if section_bar_starts:
        sections = intro_bars + np.array(section_bar_starts, int)
    elif section_bars:
        sections = np.arange(intro_bars, bars, section_bars)
    else:
        sections = np.array([], int)
    busy_rng = np.random.default_rng(seed + 1000)  # apart from the drum rng
    busy_groups = {
        (i, g)
        for i in range(len(section_lengths or []))
        for g in range(section_lengths[i] // 4)
        if busy_rng.random() < busy_fraction
    }
    busy_bars = set(np.flatnonzero(busy_rng.random(bars) < fill_fraction).tolist())
    section_starts = downbeats[sections]

    drums = _Drums(_kick(sr), _snare(sr, rng), _hat(sr, rng), _crash(sr, rng))
    for i in range(pickup_beats):  # pickup: a snare roll
        _add(signal, beats[i], 0.6 * drums.snare, sr)
    plan = _Plan(
        bars,
        section_bars,
        intro_bars,
        half_time_bars,
        section_bar_starts,
        frozenset(busy_bars),
        frozenset(busy_groups),
        subtle_sections,
    )
    for bar, (start, n) in enumerate(zip(bar_starts, layout, strict=True)):
        _render_bar(signal, sr, beat, start, n, bar, plan, drums)

    peak = np.abs(signal).max()
    signal = (0.9 * signal / peak).astype(np.float32)
    return SynthSong(
        signal, sr, beats, downbeats, section_starts, 0.0, total_beats * beat
    )


def pad_silence(song: SynthSong, head: float, tail: float = 0.0) -> SynthSong:
    """Put digital silence before the song and after its own silent tail"""
    padded = np.concatenate(
        [
            np.zeros(round(head * song.sr), dtype=np.float32),
            song.signal,
            np.zeros(round(tail * song.sr), dtype=np.float32),
        ]
    )
    return SynthSong(
        padded,
        song.sr,
        song.beats + head,
        song.downbeats + head,
        song.section_starts + head,
        song.music_start + head,
        song.music_end + head,
    )


def fade(song: SynthSong, fade_in: float = 0.0, fade_out: float = 0.0) -> SynthSong:
    """Fade the song linearly in over its first seconds and out to zero over its last"""
    signal = song.signal.copy()
    start = round(song.music_start * song.sr)
    end = round(song.music_end * song.sr)
    n_in, n_out = round(fade_in * song.sr), round(fade_out * song.sr)
    if n_in:
        signal[start : start + n_in] *= np.linspace(0, 1, n_in, dtype=np.float32)
    if n_out:
        signal[end - n_out : end] *= np.linspace(1, 0, n_out, dtype=np.float32)
    return SynthSong(
        signal,
        song.sr,
        song.beats,
        song.downbeats,
        song.section_starts,
        song.music_start,
        song.music_end,
    )


def synth_noise(seconds: float, sr: int = 22050, seed: int = 0) -> np.ndarray:
    """White noise at a moderate level"""
    rng = np.random.default_rng(seed)
    return (0.3 * rng.standard_normal(int(seconds * sr))).clip(-1, 1).astype(np.float32)


def write_wav(path: Path, signal: np.ndarray, sr: int) -> None:
    """Write a mono 16-bit wav"""
    pcm = (np.clip(signal, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
