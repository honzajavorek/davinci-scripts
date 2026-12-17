# Beat Markers Implementation Plan

**Status:** not started

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A *Beat Markers* script in DaVinci Resolve's Scripts menu that puts beat, bar, 4-bar and 8-bar phrase markers on the selected Media Pool clips.

**Architecture:** An analyser package (`davinci_scripts.beats`, run through `uv`) decodes audio with `ffmpeg`, detects beats and downbeats with `beat_this`, keeps only confident bars and phrases, and prints JSON. A stdlib-only package (`davinci_scripts.resolve`) runs inside Resolve's bundled Python 3.14: it picks the clips, calls the analyser as a subprocess, and replaces its own markers on each `MediaPoolItem`. A menu script in `resolve/Utility/` is symlinked into Resolve's Scripts folder.

**Tech Stack:** Python, uv with `uv_build`, `beat-this` 1.1 (PyTorch, torchaudio), numpy, click, ffmpeg (Homebrew), pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-17-beat-markers-design.md`

## Global Constraints

- Confidentiality (`AGENTS.md`): no real song, artist, project or file name anywhere in the repo or in commits. Tests use only audio synthesised in `tests/synth.py`.
- `README.md` is updated whenever a change affects what the script does or how to use it.
- Every function either computes or does I/O, not both. Parse strictly, fail loudly: raise on unseen values, don't guess.
- `src/davinci_scripts/__init__.py` and everything under `src/davinci_scripts/resolve/` use only the standard library and must run on Python 3.14 (Resolve's bundled interpreter).
- Marker colours: beat `Cream`, bar `Sky`, half-phrase `Yellow`, phrase `Red`. Names: `Beat`, `Bar <n>`, `4 bars`, `Phrase <n>`. Duration 1 frame. `customData` = `davinci-scripts:beats`.
- One marker per frame; the higher level wins: phrase > half-phrase > bar > beat.
- External tools by absolute path: `/opt/homebrew/bin/uv`, `/opt/homebrew/bin/ffmpeg`.
- Cache directory: `~/Library/Caches/davinci-scripts/`.
- Commits are small and follow the repo's existing style; the shared commit gate runs ruff and pytest.

## Review Focus

1. A clip whose file has no audio stream (a silent video) → the analyser exits non-zero with a clear message; the Resolve script reports it and goes on to the next clip. Tests: Task 1 (`test_load_audio_without_audio_stream_raises`) and Task 6 (`test_run_continues_after_failing_clip`).
2. Honza's own marker sits on a frame the script wants → it stays untouched, that marker is skipped, and the summary counts it. Test: Task 6 (`test_apply_keeps_foreign_marker_on_same_frame`).
3. Silence, noise or a clip under 8 bars → no crash; beats if any, no bars or phrases, and the skipped stretches are reported. Tests: Task 4 (`test_no_phrases_when_too_few_bars`) and Task 5 (`test_analyze_noise_gives_no_bars`).
4. Media offline or an empty `File Path` (a generator or compound clip) → reported and skipped, never passed to the analyser. Test: Task 6 (`test_run_skips_clip_without_file_path`).
5. Clip frame rates like `23.976`, `29.97` and `25` → marker frames rounded correctly, and nothing at or past the clip's last frame. An unparsable FPS raises. Test: Task 6 (`test_plan_markers_frame_rounding_and_bounds`).

---

### Task 1: Project scaffold, synthetic songs, audio decoding

**Implementer:** sonnet (the synthetic songs must be musical enough for a neural beat tracker to follow; that takes judgement)

**Files:**
- Create: `pyproject.toml`, `.python-version` (`3.13`), `.gitignore`, `src/davinci_scripts/__init__.py` (empty), `src/davinci_scripts/beats/__init__.py`, `src/davinci_scripts/beats/audio.py`, `tests/synth.py`, `tests/test_audio.py`, `tests/test_synth.py`

**Interfaces:**
- Produces:
  - `davinci_scripts.beats.audio.SAMPLE_RATE = 22050`
  - `load_audio(path: Path, sr: int = SAMPLE_RATE) -> np.ndarray`: mono float32 in [-1, 1]. Raises `AudioError` (defined there) if the file is missing, has no audio stream, or ffmpeg fails.
  - `tests/synth.py`:
    - `synth_song(bpm=120.0, beats_per_bar=4, bars=32, sr=22050, section_bars=None, pickup_beats=0, odd_bars=None, seed=0) -> SynthSong`
    - `odd_bars: dict[int, int]` maps a bar index to its beat count, e.g. `{12: 2}` for a 2/4 bar.
    - `SynthSong` dataclass: `signal: np.ndarray`, `sr: int`, `beats: np.ndarray`, `downbeats: np.ndarray`, `section_starts: np.ndarray`. The arrays are ground-truth times in seconds.
  - `synth_noise(seconds: float, sr=22050, seed=0) -> np.ndarray`
  - `write_wav(path: Path, signal: np.ndarray, sr: int) -> None`, using the stdlib `wave` module and int16.

- [ ] **Step 1: Scaffold**

`pyproject.toml`:
- project `davinci-scripts`, `requires-python = ">=3.13"`;
- dependencies `beat-this>=1.1`, `numpy`, `click`;
- `[project.scripts] davinci-scripts = "davinci_scripts.cli:main"`, so the CLI module comes in Task 5;
- build backend `uv_build` (match the version range to the installed uv 0.13);
- dev group `pytest`, `ruff`;
- `[tool.ruff.lint] extend-select = ["C90"]`, mccabe `max-complexity = 6`.

`.gitignore`: `.venv/`, `__pycache__/`, `.superpowers/`.

Run `uv sync`. Expected: resolves and installs torch.

- [ ] **Step 2: Write the failing tests**

```python
# tests/test_synth.py
def test_synth_ground_truth_4_4():
    song = synth_song(bpm=120, beats_per_bar=4, bars=8)
    assert len(song.beats) == 32 and len(song.downbeats) == 8
    assert np.allclose(np.diff(song.beats), 0.5)
    assert len(song.signal) >= song.beats[-1] * song.sr

def test_synth_pickup_and_odd_bar():
    song = synth_song(bpm=120, beats_per_bar=4, bars=8, pickup_beats=1, odd_bars={4: 2})
    assert song.beats[0] < song.downbeats[0]          # pickup beat before bar 1
    bar_beats = np.diff(np.searchsorted(song.beats, song.downbeats))
    assert bar_beats[4] == 2

def test_synth_sections():
    song = synth_song(bars=32, section_bars=8)
    assert np.allclose(song.section_starts, song.downbeats[[0, 8, 16, 24]])

# tests/test_audio.py
def test_load_audio_roundtrip_wav(tmp_path): ...   # write_wav then load_audio: same length ±1 %, float32, mono, peak > 0.1
def test_load_audio_from_video_container(tmp_path): ...  # ffmpeg-encode the wav to .mp4 (AAC) with a black video stream; load_audio works
def test_load_audio_missing_file_raises(tmp_path): ...   # AudioError
def test_load_audio_without_audio_stream_raises(tmp_path): ...  # ffmpeg-make a video-only .mp4; AudioError mentions "no audio"
```

- [ ] **Step 3: Run them.** `uv run pytest tests/test_synth.py tests/test_audio.py -v`. Expected: FAIL (import errors).

- [ ] **Step 4: Implement `synth_song`, `synth_noise` and `write_wav`**

Make the songs sound like music, not a metronome:
- **drums:** kick on beat 1 (and on beat 3 in 4/4), snare on the other beats, hi-hat on eighths;
- **bass:** a bass note held from each downbeat;
- **chords:** a sustained chord per bar.

When `section_bars` is set, change the chord progression and the timbre (e.g. add a lead line or a brighter pad) at each section start, and put a crash (filtered noise burst) on it. Make every section's content the same within itself, so the only structural change falls on section boundaries.

- [ ] **Step 5: Implement `load_audio`**

Use `ffprobe` (same folder as ffmpeg) to check that the file has an audio stream. Then run `ffmpeg -i path -ac 1 -ar sr -f f32le -` and read stdout with `np.frombuffer`. Raise `AudioError` with ffmpeg's stderr if it fails.

- [ ] **Step 6: Run the tests.** Same command. Expected: PASS. `uv run ruff check && uv run ruff format --check`. Expected: clean.

- [ ] **Step 7: Commit** `pyproject.toml uv.lock .python-version .gitignore src tests`: "Scaffold, synthetic songs, audio decoding"

---

### Task 2: Beat and downbeat detection

**Implementer:** sonnet (model behaviour on synthetic audio may need generator tuning)

**Files:**
- Create: `src/davinci_scripts/beats/detect.py`, `tests/conftest.py`, `tests/test_detect.py`

**Interfaces:**
- Consumes: `SAMPLE_RATE` (Task 1), `synth_song` (Task 1)
- Produces:
  - `Detection` frozen dataclass:
    - `beats: np.ndarray` and `downbeats: np.ndarray`, in seconds;
    - `downbeat_activation: np.ndarray`, the sigmoid of the downbeat logits per frame;
    - `frame_rate: float` (50.0).
  - `Detector` class: `Detector(device: str | None = None)` loads the `final0` checkpoint once, using `mps` if available and CPU otherwise. `detector(signal: np.ndarray, sr: int) -> Detection`.
  - Fixture `detector` in `tests/conftest.py`, scoped to the session.

- [ ] **Step 1: Write the failing tests**

```python
def f_measure(est, ref, tol=0.07) -> float: ...   # helper in test file, standard beat F-measure

def test_detect_4_4(detector):
    song = synth_song(bpm=120, beats_per_bar=4, bars=24)
    d = detector(song.signal, song.sr)
    assert f_measure(d.beats, song.beats) >= 0.9
    assert f_measure(d.downbeats, song.downbeats) >= 0.9

def test_detect_3_4(detector):
    song = synth_song(bpm=100, beats_per_bar=3, bars=24)
    d = detector(song.signal, song.sr)
    assert f_measure(d.downbeats, song.downbeats) >= 0.9

def test_activation_shape(detector):
    song = synth_song(bars=8)
    d = detector(song.signal, song.sr)
    assert abs(len(d.downbeat_activation) / d.frame_rate - len(song.signal) / song.sr) < 0.1
```

- [ ] **Step 2: Run them.** `uv run pytest tests/test_detect.py -v`. Expected: FAIL (no module).

- [ ] **Step 3: Implement `Detector`**

Use `beat_this.inference.Audio2Frames` to get the beat and downbeat logits. Then use beat_this's `minimal` postprocessor on those same logits, so inference runs once. If the tests fail because the synthetic songs are too thin for the model, improve `tests/synth.py` rather than lowering the thresholds. Note in the ledger whether MPS and CPU give the same results and how long each takes.

- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit**: "Beat and downbeat detection with beat_this"

---

### Task 3: Confident bars

**Implementer:** sonnet (the confidence rule is an algorithm the tests only bound)

**Files:**
- Create: `src/davinci_scripts/beats/bars.py`, `tests/test_bars.py`

**Interfaces:**
- Consumes: `Detection` fields as plain arrays (pure function, no model).
- Produces:
  - `Span = tuple[float, float]`
  - `Bars` frozen dataclass:
    - `starts: np.ndarray`: the start times of all detected bars;
    - `confident: np.ndarray[bool]`, one flag per bar;
    - `meter: int | None`;
    - `skipped: list[Span]`;
    - `confidence: float`: the share of bars that are confident.
  - `confident_bars(beats, downbeats, downbeat_activation, frame_rate) -> Bars`

Rule: `meter` is the most common number of beats per bar. A bar is confident only when all of these hold:
- its beat count equals `meter`;
- its length is within 10 % of the median of the up to 8 bars around it;
- the downbeat activation peak within ±2 frames of its start is at least 0.5.

Any leading partial bar (a pickup) is not a bar. Its beats come before `starts[0]`, so it is never marked as one. Consecutive unconfident bars merge into one `skipped` span, from the bar's start to the next bar's start. The tests may tune the thresholds; record the final values in the ledger.

- [ ] **Step 1: Write the failing tests.** Inputs are built by hand from `synth_song(...)`'s ground truth, with activation as an array of 0.9 at downbeat frames and 0 elsewhere.

```python
def test_steady_song_all_confident(): ...   # 4/4, 32 bars → meter 4, all confident, skipped == [], confidence == 1.0
def test_3_4_meter(): ...                    # meter 3, all confident
def test_odd_bar_skipped_only_locally(): ...  # odd_bars={12: 2} → exactly bar 12 unconfident; skipped == [(starts[12], starts[13])]
def test_pickup_not_a_bar(): ...             # pickup_beats=1 → starts[0] == first true downbeat, all confident
def test_weak_activation_skipped(): ...      # activation 0.2 at bars 5–6 → those two unconfident, one merged span
def test_no_downbeats(): ...                 # empty downbeats → starts empty, meter None, confidence 0.0
```

- [ ] **Step 2: Run them.** `uv run pytest tests/test_bars.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `confident_bars`**
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit**: "Keep only confident bars"

---

### Task 4: Phrases and half-phrases

**Implementer:** sonnet (structural-novelty scoring and its threshold)

**Files:**
- Create: `src/davinci_scripts/beats/phrases.py`, `tests/test_phrases.py`

**Interfaces:**
- Consumes: `Bars` (Task 3), `synth_song` (Task 1)
- Produces:
  - `bar_features(signal: np.ndarray, sr: int, starts: np.ndarray) -> np.ndarray` returns `(n_bars, d)`: the mean log-mel (torchaudio, 64 mels) per bar, plus a 12-bin chroma.
  - `Phrases` frozen dataclass:
    - `phrases: np.ndarray` and `half_phrases: np.ndarray`, as bar start times;
    - `skipped: list[Span]`;
    - `phrase_confidence: float` and `half_confidence: float`.
  - `find_phrases(bars: Bars, features: np.ndarray) -> Phrases`, pure.

Method:
1. **Stretches.** Work per stretch of consecutive confident bars. A stretch needs at least 16 bars for 8-bar grouping and at least 8 for 4-bar grouping; shorter ones go to `skipped`.
2. **Novelty.** At bar `b` it is the cosine distance between the mean features of bars `[b-4, b)` and `[b, b+4)`, z-scored within the stretch.
3. **Group length G = 8.**
   - For each offset `o` in `0..7`, score = the mean novelty at bars `≡ o (mod 8)` minus the mean novelty at all other bars.
   - Take the best offset. Its score, squashed to 0–1, is the stretch's confidence.
   - If it passes the threshold, phrases go on bars `o, o+8, …`. Half-phrases go on `o+4, o+12, …` when the score of those positions against the rest also passes.
4. **Group length G = 4 only.** If G = 8 fails, try G = 4 the same way. If that passes, the stretch gets half-phrases only.
5. **Neither passes:** the stretch goes to `skipped`.

Tune the threshold on the tests below. The `no structure` test is the anti-goal guard: it must not produce any phrases.

- [ ] **Step 1: Write the failing tests**

```python
def test_8_bar_sections():
    song = synth_song(bars=48, section_bars=8, pickup_beats=0)
    p = phrases_for(song)                # helper: ground-truth Bars + bar_features + find_phrases
    assert np.allclose(p.phrases, song.downbeats[[0, 8, 16, 24, 32, 40]], atol=0.01)
    assert np.allclose(p.half_phrases, song.downbeats[[4, 12, 20, 28, 36, 44]], atol=0.01)

def test_4_bar_sections_give_half_phrases_only():
    song = synth_song(bars=32, section_bars=4)
    p = phrases_for(song)
    assert len(p.phrases) == 0 and len(p.half_phrases) == 8

def test_no_structure_no_phrases():
    p = phrases_for(synth_song(bars=48, section_bars=None))
    assert len(p.phrases) == 0 and len(p.half_phrases) == 0 and p.skipped

def test_sections_offset_by_pickup_bars():
    # sections start at bar 2 (two intro bars before the first section)
    ...                                    # phrases on downbeats[2], [10], …

def test_no_phrases_when_too_few_bars():
    p = phrases_for(synth_song(bars=6, section_bars=4))
    assert len(p.phrases) == 0 and len(p.half_phrases) == 0
```

If `synth_song` can't express "two intro bars before the first section", add an `intro_bars` parameter to it.

- [ ] **Step 2: Run them.** `uv run pytest tests/test_phrases.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `bar_features` and `find_phrases`**
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit**: "Detect 8-bar phrases and 4-bar groups"

---

### Task 5: Analysis JSON, cache, CLI

**Implementer:** cheap

**Files:**
- Create: `src/davinci_scripts/beats/analysis.py`, `src/davinci_scripts/beats/cache.py`, `src/davinci_scripts/cli.py`, `tests/test_analysis.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `load_audio`, `AudioError` (Task 1), `Detector` (Task 2), `confident_bars` (Task 3), `bar_features` and `find_phrases` (Task 4)
- Produces:
  - `ANALYSIS_VERSION = 1`
  - `build_analysis(duration: float, detection: Detection, bars: Bars, phrases: Phrases) -> dict`, pure. It returns:
    - `{"version": 1, "duration": float, "meter": int | None, "levels": [...]}`;
    - `levels` holds four entries in the order beat, bar, half-phrase, phrase. Each is `{"level", "times": [float], "skipped": [{"start", "end"}], "confidence": float}`;
    - beat has `skipped: []` and `confidence: 1.0`;
    - bar `times` are the confident bar starts only.
  - `analyze_file(path: Path, detector: Detector) -> dict`: I/O, glues everything together.
  - `cache.key(path: Path) -> str` comes from the resolved path, size, mtime_ns and `ANALYSIS_VERSION`. `cache.load(key) -> dict | None` and `cache.store(key, analysis) -> None` work under `~/Library/Caches/davinci-scripts/`; the directory can be overridden with the env var `DAVINCI_SCRIPTS_CACHE`, for tests.
  - The CLI is a click group. `davinci-scripts beats PATH [--no-cache]` prints the analysis JSON on stdout and exits 0. On `AudioError` it prints the message to stderr and exits 2.

- [ ] **Step 1: Write the failing tests**

```python
def test_build_analysis_shape(): ...           # hand-made Detection/Bars/Phrases → exact dict, levels order, JSON-serialisable
def test_analyze_noise_gives_no_bars(detector, tmp_path): ...  # synth_noise(20) → bar/half-phrase/phrase times empty, no exception
def test_cli_prints_json(tmp_path, monkeypatch): ...   # CliRunner on a synth wav; output parses; 4 levels
def test_cli_cache_hit(tmp_path, monkeypatch): ...      # second run doesn't call the detector (monkeypatch Detector to count)
def test_cli_audio_error_exit_2(tmp_path): ...          # missing file → exit 2, message on stderr
```

- [ ] **Step 2: Run them.** `uv run pytest tests/test_analysis.py tests/test_cli.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** On a cache hit `Detector` isn't created at all (loading the model is the slow part).
- [ ] **Step 4: Run them.** Expected: PASS. Then by hand: `uv run davinci-scripts beats <a synth wav>` prints JSON.
- [ ] **Step 5: Commit**: "Analysis JSON, cache and CLI"

---

### Task 6: Resolve-side logic (stdlib only)

**Implementer:** cheap

**Files:**
- Create: `src/davinci_scripts/resolve/__init__.py` (empty), `src/davinci_scripts/resolve/markers.py`, `src/davinci_scripts/resolve/run.py`, `tests/fake_resolve.py`, `tests/test_resolve_markers.py`, `tests/test_resolve_run.py`

**Interfaces:**
- Consumes: the analysis JSON shape (Task 5), only as a dict.
- Produces, in `markers.py` (pure):
  - `TAG = "davinci-scripts:beats"`
  - `COLORS = {"beat": "Cream", "bar": "Sky", "half-phrase": "Yellow", "phrase": "Red"}`
  - `Marker` frozen dataclass: `frame: int`, `color`, `name`, `note`, `level`
  - `parse_fps(value: str) -> float` accepts `"25"`, `"23.976"` and `"29.97 DF"`, and raises `ValueError` on anything else.
  - `plan_markers(analysis: dict, fps: float, frames: int) -> list[Marker]`:
    - `frame = round(t * fps)`, dropped if `< 0` or `>= frames`;
    - one per frame, the highest level winning;
    - names `Beat`, `Bar <n>` (n counts the bars in order of time, 1-based, over the confident bars), `4 bars`, `Phrase <n>`;
    - the note is `"<level>, confidence <0.00>"`.
  - `pick_clips(page: str, timeline_items: list, pool_items: list) -> list`. On page `"edit"` or `"cut"` it returns `[t.GetMediaPoolItem() for t in timeline_items]` if `timeline_items` isn't empty; otherwise `pool_items`. It drops `None` and duplicates, and keeps the order.
- Produces, in `run.py` (I/O):
  - `UV = "/opt/homebrew/bin/uv"`
  - `analyse(path: str, repo: Path) -> dict` runs `[UV, "run", "--project", str(repo), "davinci-scripts", "beats", path]`. If the exit code isn't 0 it raises `AnalysisFailed(stderr)`.
  - `apply_markers(item, markers: list[Marker]) -> ApplyReport`:
    1. Delete every existing marker whose `customData == TAG`, with `DeleteMarkerAtFrame`.
    2. Call `AddMarker(frame, color, name, note, 1, TAG)` for each marker.
    3. When a frame already holds someone else's marker, skip it and count it.

    `ApplyReport` has `added: dict[level, int]`, `skipped_foreign: int` and `removed: int`.
  - `main(resolve, repo: Path, log=print) -> None`:
    1. Get the page with `resolve.GetCurrentPage()`, the project and its Media Pool, and the current timeline, which may be `None`.
    2. Pick the clips with `pick_clips`, passing `timeline.GetSelectedClips()` (or `[]` with no timeline) and `media_pool.GetSelectedClips()`.
    3. For each clip, read `GetClipProperty("File Path")`, `"FPS"` and `"Frames"`, then `analyse`, `plan_markers` and `apply_markers`.
    4. Log one summary line per clip, covering markers per level, meter, the skipped stretches as `m:ss–m:ss`, and foreign-marker skips.
    5. If a clip fails, log it and go on to the next.

    With nothing selected it logs `"Select clips in the Media Pool or on the timeline first."` and returns.
- `tests/fake_resolve.py` holds the fakes: `FakeResolve`, `FakeProject`, `FakeMediaPool`, `FakeTimeline`, `FakeTimelineItem` and `FakeMediaPoolItem`. `FakeMediaPoolItem` keeps its markers in a dict that `GetMarkers()` returns. Its `AddMarker` returns `False` if the frame is taken, like Resolve does.

- [ ] **Step 1: Write the failing tests**

```python
def test_plan_markers_priority(): ...                       # same time on beat/bar/phrase → one Red "Phrase 1"
def test_plan_markers_frame_rounding_and_bounds(): ...      # 23.976 and 25 fps exact frames; t beyond clip dropped; parse_fps("abc") raises
def test_bar_numbering_counts_confident_bars(): ...
def test_pick_clips_by_page(): ...                          # edit+timeline sel → timeline; media page → pool; edit, empty timeline sel → pool
def test_apply_replaces_only_own_markers(): ...             # existing own + foreign markers; rerun → own replaced, foreign kept; removed count
def test_apply_keeps_foreign_marker_on_same_frame(): ...    # foreign at frame 50, planned beat at 50 → foreign intact, skipped_foreign == 1
def test_run_skips_clip_without_file_path(): ...            # File Path "" → logged, analyse not called
def test_run_continues_after_failing_clip(): ...            # first clip AnalysisFailed → logged, second clip gets markers
def test_run_nothing_selected(): ...
def test_resolve_package_is_stdlib_only(): ...              # subprocess: python -I -c "import sys; sys.path.insert(0, 'src'); import davinci_scripts.resolve.run; assert not {'numpy','torch','click'} & set(sys.modules)"
```

`analyse` is monkeypatched in the `run` tests.

- [ ] **Step 2: Run them.** `uv run pytest tests/test_resolve_markers.py tests/test_resolve_run.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `markers.py` and `run.py`**
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Commit**: "Resolve-side marker planning and application"

---

### Task 7: Menu script, install command, README

**Implementer:** cheap

**Files:**
- Create: `resolve/Utility/Beat Markers.py`, `src/davinci_scripts/install.py`, `tests/test_install.py`, `README.md`
- Modify: `src/davinci_scripts/cli.py` (add the `install` command)

**Interfaces:**
- Consumes: `davinci_scripts.resolve.run.main` (Task 6)
- Produces:
  - `install.SCRIPTS_DIR = Path.home() / "Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts"`
  - `install.install(repo: Path, scripts_dir: Path = SCRIPTS_DIR) -> Path`:
    - it makes `scripts_dir / "Utility"` and symlinks `scripts_dir / "Utility" / "davinci-scripts"` to `repo / "resolve" / "Utility"`;
    - it returns the link;
    - it's idempotent;
    - if the link name exists and isn't that link, it raises `FileExistsError`.
  - CLI: `davinci-scripts install` prints the link path.
  - `resolve/Utility/Beat Markers.py`:
    1. It resolves its own real path (`os.path.realpath(__file__)`). If Resolve doesn't set `__file__`, fall back to the `install` symlink target found from `SCRIPTS_DIR`; Task 8 verifies which applies.
    2. It takes the repo root as the parent of `resolve/`, inserts `repo/src` into `sys.path`, and calls `run.main(resolve, repo)`. `resolve` is the global Resolve provides.

- [ ] **Step 1: Write the failing tests**

```python
def test_install_creates_link(tmp_path): ...          # link exists, resolves to repo/resolve/Utility
def test_install_is_idempotent(tmp_path): ...
def test_install_refuses_foreign_file(tmp_path): ...  # FileExistsError
def test_menu_script_runs_main(tmp_path, monkeypatch): ...  # exec the script file with a FakeResolve global and monkeypatched analyse → markers added
```

- [ ] **Step 2: Run them.** `uv run pytest tests/test_install.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `install.py`, the CLI command and the menu script**
- [ ] **Step 4: Run them.** Expected: PASS.
- [ ] **Step 5: Write `README.md`**

Brief and for a person (`AGENTS.md`). It covers:
- what Beat Markers does;
- the four colours and what each means;
- that uncertain stretches get no bar or phrase markers, and that the Console summary says where;
- that it runs on the clips selected on the timeline (Edit or Cut page) or in the Media Pool;
- that re-running replaces only its own markers;
- install, once: `uv sync`, `uv run davinci-scripts install`, restart Resolve;
- use: *Workspace → Scripts → davinci-scripts → Beat Markers*, with the summary in *Workspace → Console*;
- that the first run downloads the model (a few hundred MB).

- [ ] **Step 6: Commit**: "Menu script, install command, README"

---

### Task 8: Verify in Resolve

**Implementer:** main session (needs Resolve on Honza's screen; ask Honza before starting, since switching projects closes his open one)

**Files:**
- Modify, only if the checks below demand it: `resolve/Utility/Beat Markers.py`, `src/davinci_scripts/resolve/*.py`, `src/davinci_scripts/install.py`, `README.md`

Only in a new project named `davinci-scripts test`. Import only synthetic media from `tests/synth.py`: a WAV with 8-bar sections, and the same audio muxed into an MP4. Never open or change any other project.

- [ ] **Step 1:** Ask Honza for the go-ahead. Run `uv run davinci-scripts install`, then start or restart Resolve.
- [ ] **Step 2:** Find out whether the terminal can drive Resolve. Run `ResolvePython -c "import DaVinciResolveScript as d; print(d.scriptapp('Resolve'))"`. If it returns `None`, use computer use for everything below.
- [ ] **Step 3:** Check that *Workspace → Scripts* lists `davinci-scripts → Beat Markers`, i.e. that the nested symlinked folder works. If it doesn't, change `install` to link the script file itself, fix the tests, and update the README.
- [ ] **Step 4:** Run it on the WAV in the Media Pool. Check the result:
  - the markers line up with the clicks when played or scrubbed;
  - the colours are right;
  - the Console summary appears.

  Note what `FPS` and `Frames` the audio-only clip reports. If marker frames don't line up, fix `plan_markers` with a test that uses those values.
- [ ] **Step 5:** Add a marker by hand on the MP4 clip, put the MP4 on a timeline, select it on the Edit page, and run the script twice. Check that:
  - the hand marker survives;
  - there are no duplicate script markers;
  - the timeline selection was used.
- [ ] **Step 6:** Delete the `davinci-scripts test` project, run the full test suite, commit whatever fixes were needed, and update `**Status:**`.
