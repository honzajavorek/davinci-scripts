# Odd meters: implementation plan

**Status:** Not started

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development. Steps use checkboxes.

**Goal:** Bars in long sections of 5 or 7 beats a bar, the 4/4 parts of such a song keep their bars, and no wrong bars where the meter is unclear.

**Architecture:** A new pure module `beats/meter.py` finds odd sections from how the beat-level sound repeats, and picks their bar start from the beat model's downbeat activation. `bars.py` judges each bar against its own expected beat count. `analysis.py` wires it in, computing the frame features once for meter and phrases.

**Tech stack:** Python, numpy, beat_this (via `Detector`), pytest.

**Spec:** `docs/superpowers/specs/2026-12-19-odd-meters-design.md`: exact rules and values are there. A working prototype, checked on the fixtures and on real tracks, is in the plan's workspace: `.superpowers/sdd/2026-12-19-odd-meters/prototype-meter.py` (scratch code: read it for the algorithm, don't copy its style). It is git-ignored; the spec is the authority.

## Global Constraints

- `AGENTS.md`: bugs seen on real tracks are fixed test-first on synthetic audio that has the same quality, shown to fail on the current code for that reason (and a variant without it passes). Real tracks are confidential: nothing about them in git (names, durations, tempos, results).
- Code rules: a function computes or does I/O, never both; parse strictly, fail loudly; one-sentence docstrings end without a period.
- Each task that changes analysis output bumps `ANALYSIS_VERSION` in `beats/analysis.py` by one.
- Implementers never run the real install, `launchctl`, `osascript`, `open` or `trash`, and don't touch `~/Movies` or `~/Library`. They don't read `.test-media/` (confidential); the controller checks real tracks.
- Values from the spec, verbatim: `MIN_METER` 2; windows 32 beats, step 8, lags 2–14, at least 16 pairs per lag; periods 3–7, odd periods 5 and 7; period lead 0.10; odd section at least 6 bars; bar start only in sections of at least 16 bars; tie 0.05; phase lead 0.05; activation window ±2 frames.

## Review Focus

- A 4/4 song with a strong one-bar riff: no odd section, bars unchanged (Task 2 test on the 4/4 riff features; Task 3 detector test).
- A song in 5 or 7 throughout, with a few of the beat model's bars left in the edge strips: `meter` is 5 or 7, from the confident bars (Task 3 test).
- An odd section at the very start or end of the track: windows and the local lead must not index past the ends (Task 2 tests with sections touching both ends).
- A short odd section (6–15 bars): no bars in it and none of the beat model's downbeats there (Task 3 test on the mixed song).
- Tracks with no beats or no downbeats (noise, silence): the new code must not raise where the old code returned no bars (existing noise test still passes; Task 2 test on fewer beats than a window).

---

### Task 1: One-beat bars aren't bars

**Implementer:** cheap

**Files:** `tests/synth.py`, `src/davinci_scripts/beats/bars.py`, `src/davinci_scripts/beats/halftime.py`, `tests/test_bars.py`, `tests/test_halftime.py`, `tests/test_analysis.py`, `src/davinci_scripts/beats/analysis.py`.

**Interfaces:**
- `synth_song(..., riff: bool = False)`: with `riff`, each bar holds one chord for the whole bar, and the bass plays one note per beat at `root + RIFF[k % 7]` for beat k of the bar, `RIFF = [0, 12, 7, 10, 0, 3, 5]` (module constant). Half-time bars ignore `riff`. Without `riff`, output is bit-identical to today (check an existing fixture's signal hash before and after).
- `usual_count(counts) -> int`: the most common count among counts ≥ `MIN_METER`, ties to the smaller; 0 if there is none.

- [ ] Fixture: add `riff`. Show on the current code with the real detector: `synth_song(beats_per_bar=7, bars=24, section_bars=8, subtle_sections=True, riff=True)` gets meter None and `fill_half_time` inserts downbeats (seeds 0 and 1). The same with `beats_per_bar=4` gets meter 4, all bars confident, nothing inserted. Record the numbers in the report.
- [ ] Failing unit tests: `usual_count([1, 1, 1, 4, 4])` is 4; `usual_count([1, 1])` is 0; `fill_half_time` with beats every 0.5 s and a downbeat on every beat but two 2-beat bars inserts nothing; `confident_bars` on downbeats on every beat gives meter None, no confident bar (a guard: passes today too).
- [ ] Failing detector test: on the 7/4 riff song (seed 0), `fill_half_time` on the trimmed detection inserts no downbeat.
- [ ] Implement in `bars.py` and `halftime.py` (insert nothing when `usual_count` is 0). Bump `ANALYSIS_VERSION`. Full suite passes.
- [ ] Commit.

### Task 2: Odd sections from repetition

**Implementer:** sonnet (windowed similarity, trimming and edge cases at the track ends)

**Files:** create `src/davinci_scripts/beats/meter.py`, `tests/test_meter.py`; modify `src/davinci_scripts/beats/phrases.py` (rename `_frame_features` to public `frame_features`; `bar_features` takes frames).

**Interfaces:**
- `frame_features(signal, sr) -> np.ndarray` (frames, 76), in `phrases.py`, unchanged behaviour.
- `bar_features(frames: np.ndarray, sr: int, starts: np.ndarray) -> np.ndarray`: takes frames instead of the signal; same output.
- In `meter.py`:
  - `beat_features(frames: np.ndarray, sr: int, beats: np.ndarray) -> np.ndarray` (beats, 76): per-beat mean, columns z-scored over the track, rows unit length. The last beat lasts the median interval. Fewer than 2 beats: shape (len(beats), 76) of zeros.
  - `@dataclass(frozen=True) class OddSection: first: int; end: int; outer_first: int; outer_end: int; period: int`: beat indices; `first:end` is the trimmed section, `outer_first:outer_end` the run before trimming (strips without bars).
  - `odd_sections(features: np.ndarray) -> list[OddSection]`, in beat order.

- [ ] Failing unit tests on constructed features (random unit vectors repeating every P beats, seeded):
  - 160 beats repeating every 7: one section, period 7, covering beats 0..160 within 2 beats at each end.
  - every 5: one section, period 5.
  - every 4, and every 3: no sections.
  - 112 beats in 7, 64 in 4, 112 in 7: two sections of period 7; the 4-beat part (beats 112..176) is outside both trimmed sections.
  - 30 beats repeating in 7 (shorter than 6 bars): no section. Fewer beats than one window (20): no section, no error.
  - 35 beats in 7 inside 100 beats of noise: no section (under 6 bars after trimming), no error.
- [ ] Failing audio tests (no detector, use the song's true beats): `odd_sections(beat_features(frame_features(song.signal, sr), sr, song.beats))`:
  - 7/4 riff song (`bars=24, section_bars=8, subtle_sections=True, riff=True`, seeds 0 and 1): one section of period 7 covering all but at most 2 beats at each end.
  - 5/4 riff song: one section of period 5.
  - 4/4 riff song and plain `synth_song(bars=40, section_bars=8)`: no section.
- [ ] Implement per the spec. Refactor `bar_features` callers (`analysis.py`, tests). Full suite passes.
- [ ] Commit.

### Task 3: Bars in odd sections

**Implementer:** sonnet (per-bar expected counts, wiring, JSON, note; detector tests)

**Files:** `src/davinci_scripts/beats/meter.py`, `src/davinci_scripts/beats/bars.py`, `src/davinci_scripts/beats/analysis.py`, `src/davinci_scripts/helper/markers.py`, `README.md`, `docs/issues/thresholds-tuned-on-synthetic-audio.md`, tests `test_meter.py`, `test_bars.py`, `test_analysis.py`, `test_helper_markers.py`.

**Interfaces:**
- `bar_start_phase(beats: np.ndarray, activation: np.ndarray, frame_rate: float, section: OddSection) -> int | None` in `meter.py`: the phase (0..P−1, counted from `section.first`), or None (section under 16 bars, or no clear lead).
- `confident_bars(beats, downbeats, downbeat_activation, frame_rate, inserted, odd: list[tuple[OddSection, int | None]] = [])` keeps its return type; `Bars` gains `odd_sections: list[tuple[float, float, int]]` (start s, end s, period). The analysis drops detector downbeats inside each section and adds the section's own starts before calling; how they're passed is the implementer's choice, as long as `confident_bars` stays pure and the bar rules follow the spec.
- Analysis JSON: `"odd_meter_sections": [{"start": float, "end": float, "beats": int}]` after `"meter"`. `analysis_note` reads it strictly (`analysis["odd_meter_sections"]`).

- [ ] Failing unit tests for `bar_start_phase` on constructed activations: one clear phase → that phase; two phases 4 apart in P=7, within 0.05 → the one followed by 4 beats; a tied pair not leading the rest by 0.05 → None; a section of 15 bars → None.
- [ ] Failing unit tests for `confident_bars`: bars of 7 inside an odd section and 4 outside are all confident, and the meter is 4; the length rule doesn't reject the first 4-beat bar after a 7-beat section; bar starts in the trimmed strips are never confident; a section without a bar start shows as one skipped span from its first beat; a track in 7 throughout, plus two unconfident 4-beat bars outside the section, gives meter 7; no confident bar gives meter None.
- [ ] Failing detector tests (`synth_song(..., subtle_sections=True, riff=True)`, seeds 0 and 1), "found" = a confident bar within 0.05 s of a true downbeat before `music_end − 1`, "wrong" = a confident bar farther than 0.05 s from every true downbeat:
  - 7/4, `bars=24, section_bars=8`: at least 90% found, none wrong, `odd_meter_sections` has one section with `beats` 7, meter 7.
  - 5/4, same: at least 90% found, none wrong, meter 5.
  - mixed, `beats_per_bar=7, bars=40, section_bars=8, odd_bars={i: 4 for i in range(16, 32)}`: none wrong, at least 13 of the 16 true 4/4 downbeats found (the prototype found 14), meter 4.
  - 4/4 riff: all bars found, `odd_meter_sections` empty.
- [ ] Failing note tests: `meter 4 (7 in places); …` with one odd section; no "(…)" without.
- [ ] Implement, wire into `analyze_file` (frames once; `odd_sections` on the trimmed detection's beats before half-time filling; filling only on downbeats outside odd sections), bump `ANALYSIS_VERSION`. Full suite and `ruff check` pass.
- [ ] README: bars in sections of 5 or 7 beats a bar, when the section is long enough; short ones are left without bars. Thresholds issue: the new values and that they rest on synthetic songs plus one real track; "longer group first" is a guess from one real track.
- [ ] Commit.

### Task 4: Check on real tracks (controller)

- [ ] On `.test-media/`: the tracks without odd sections give exactly the same bars as before; the odd-meter track gets bars in its long 7-beat section (bar starts as checked by ear) and its 4/4 section. Results stay local.
- [ ] Honza checks it in Resolve.
