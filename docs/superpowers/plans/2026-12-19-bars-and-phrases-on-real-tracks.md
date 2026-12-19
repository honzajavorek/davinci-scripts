# Bars and phrases on real tracks: implementation plan

**Status:** Done and reviewed; waiting for Honza's check in Resolve (do phrase marks land on section starts, or a bar off?)

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:subagent-driven-development. Steps use checkboxes.

**Goal:** Markers for bars, half-phrases and phrases that hold up on real music; no beat markers.

**Spec:** `docs/superpowers/specs/2026-12-19-bars-and-phrases-on-real-tracks-design.md` (exact rules and values are there).

## Global Constraints

- `AGENTS.md`: bugs seen on real tracks are fixed test-first on synthetic audio that has the same quality, shown to fail on the current code for that reason (and a variant without it passes). Real tracks are confidential: nothing about them in git (names, durations, tempos, results).
- Code rules: a function computes or does I/O, never both; parse strictly, fail loudly; one-sentence docstrings end without a period.
- Each task that changes analysis output bumps `ANALYSIS_VERSION` in `beats/analysis.py` by one.
- Implementers never run the real install, `launchctl`, `osascript`, `open` or `trash`, and don't touch `~/Movies` or `~/Library`. They don't read `.test-media/` (confidential); the controller checks real tracks.

---

### Task 1: No beat markers

**Implementer:** cheap

**Files:** `src/davinci_scripts/helper/markers.py`, `src/davinci_scripts/helper/notify.py` (if it lists beats), `README.md`, tests in `tests/test_helper_markers.py`, `tests/test_helper_notify.py`, `tests/test_helper_serve.py` as needed.

- [x] Failing test: `plan_markers` on an analysis with beat, bar, half-phrase and phrase levels returns no marker with level `beat`, and a frame that only a beat hits gets no marker.
- [x] `plan_markers` skips the `beat` level (remove it from `PRIORITY` or filter it; keep `COLORS`/names for beat only if still used, else remove them).
- [x] Notification and summary text: no beat count.
- [x] README: drop the Cream/every-beat line and say beats aren't marked (bars, 4-bar half-phrases and 8-bar phrases are).
- [x] Commit.

### Task 2: Fill half-time sections

**Implementer:** sonnet (synthetic fixture must make the detector report half tempo; bar rules change)

**Files:** `src/davinci_scripts/beats/bars.py` (or a new `beats/halftime.py`), `src/davinci_scripts/beats/analysis.py`, `tests/synth.py`, `tests/test_bars.py`, `tests/test_analysis.py`.

**Interfaces:**
- `fill_half_time(beats: np.ndarray, downbeats: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]`: filled beats, filled downbeats, the inserted downbeats.
- `confident_bars(beats, downbeats, downbeat_activation, frame_rate, inserted=np.array([]))`: inserted downbeats skip the activation rule.

- [x] Synthetic fixture: a `synth_song` option for a half-time section (some bars whose drums play a half-time pattern: kick on 1, snare on 3 of a twice-as-long pattern, hats sparse). Run the real `detector` on it with the current code: show the detector reports half tempo there and bars are skipped around it, and that the same song without the half-time section has all bars confident. Record the numbers in the report.
- [x] Failing unit tests for `fill_half_time` (gap 2× → midpoint; 1.7× and 2.4× untouched; bar with 2× meter beats → downbeat at its middle beat; nothing to fill → unchanged) and for `confident_bars` with `inserted`.
- [x] Failing detector test: the half-time song gets confident bars through the half-time section, with bar starts within 0.05 s of the true downbeats.
- [x] Implement, wire into `analyze_file` (after `trim_detection`), bump `ANALYSIS_VERSION`. Full suite passes.
- [x] Commit.

### Task 3: Phrases from the strongest changes

**Implementer:** sonnet (replaces the phrase algorithm; synthetic fixture for sparse changes; many tests change)

**Files:** `src/davinci_scripts/beats/phrases.py`, `src/davinci_scripts/beats/analysis.py`, `tests/synth.py`, `tests/test_phrases.py`, `tests/test_analysis.py`, `docs/issues/thresholds-tuned-on-synthetic-audio.md`.

**Interfaces:** `find_phrases(bars: Bars, features: np.ndarray) -> Phrases` keeps its signature and the `Phrases` fields.

- [x] Synthetic fixture: a song with sections changing only every 16 bars (some sections 8), where bars inside a section vary (fills at random bars, hat pattern changes), so changes are sparse and noisy. Show the current finder gives no phrases on it, and that the plain clean-sections song still works on the current code.
- [x] Rewrite the phrase tests to the spec's rules (peaks, z 1.5 minimum, mod-8 vote folded to mod 4, phrase position by the larger of the two votes, confidence from the margin, stretches under 8 bars skipped, no structure → skipped). Keep the meaning of tests that still apply (sections offset by intro bars, stretches scored separately, mismatched features rejected, tiny periodic differences aren't structure).
- [x] Failing detector test on the sparse-changes song: phrases fall on the true section starts (every 8 bars from them).
- [x] Implement; remove what the spec drops; bump `ANALYSIS_VERSION`. Full suite passes.
- [x] Update the thresholds issue: phrase rules now set on real tracks too (checked locally), the z 1.5 minimum still a judgement call.
- [x] Commit.

### Task 4: Check on real tracks (controller)

- [x] Run the local evaluation on `.test-media/` (bar coverage per track before/after, phrases per track). No track loses bar coverage; most get phrases. Results stay local.
- [x] README if behaviour visible to the user changed beyond Task 1.
