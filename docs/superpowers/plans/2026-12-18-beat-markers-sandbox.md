# Beat Markers for the Sandboxed Resolve: Implementation Plan

**Status:** Done. The first run in Resolve failed; the fixes are in `2026-12-18-beat-markers-first-run-fixes.md`, and Task 7's checks passed there

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** *Beat Markers* works in the free, sandboxed Mac App Store Resolve 21.2.1: a Lua menu script hands requests to a `launchd` helper through `~/Movies/davinci-scripts/`, and puts the markers it gets back on the clips.

**Architecture:** The analyser (`davinci_scripts.beats`) stays. A new package, `davinci_scripts.helper`, turns a request (a metadata CSV, with parameters in its file name) into an OTIO file of planned markers; `davinci-scripts serve` processes the request folder, and `launchd` starts it when a request appears. The Lua script exports requests, waits, imports each OTIO as a temporary timeline and copies its markers onto the clip. The old Python runner (`davinci_scripts.resolve`) and the Python menu script are removed.

**Tech Stack:** Python 3.13, uv, click, pytest, ruff; Lua 5.1 (Resolve's LuaJIT), tested through `lupa` (`lupa.lua51`); macOS `launchd`, `plistlib`.

**Spec:** `docs/superpowers/specs/2026-12-18-beat-markers-sandbox-design.md` (revises `2026-12-17-beat-markers-design.md`)

## Global Constraints

- Confidentiality (`AGENTS.md`): no real song, artist, project or file name anywhere. Tests use synthetic audio or none.
- Every function either computes or does I/O, not both. Parse strictly, fail loudly. Docstrings of one sentence end without a period.
- Shared folder: `~/Movies/davinci-scripts/` with `requests/` and `results/`. Nothing else in `~/Movies` is touched.
- Request stem: `<run>__<index>__<clip_fps>__<frames>__<timeline_fps>`, where `run` matches `[0-9A-Za-z-]+`, `index` is 1-based, and the two frame rates are Resolve's strings with each space replaced by `-` (e.g. `29.97-DF`). Requests are `requests/<stem>.csv`, results are `results/<stem>.otio`.
- Special marker names in a result: `davinci-scripts:summary` (note: the analyser summary) and `davinci-scripts:error` (note: the error message; no other markers in that result).
- Marker names `Beat`, `Bar <n>`, `4 bars`, `Phrase <n>`; colours by name in the Lua script: `Beat` Cream, `Bar …` Sky, `4 bars` Yellow, `Phrase …` Red. `customData` = `davinci-scripts:beats`. Duration 1 frame.
- Absolute tool paths: `/opt/homebrew/bin/uv`, `/opt/homebrew/bin/ffmpeg`.
- `launchd` label `davinci-scripts.serve`, plist `~/Library/LaunchAgents/davinci-scripts.serve.plist`, log `~/Library/Logs/davinci-scripts.log`.
- Resolve's scripts folder: `~/Library/Containers/com.blackmagic-design.DaVinciResolveLite/Data/Library/Application Support/Fusion/Scripts`. Nothing may write there; only Finder windows are opened on it.
- The Lua script uses only Lua 5.1 and these globals: `resolve`, `bmd` (`fileexists`, `wait`, `createuuid`, `UIDispatcher`), `fusion`/`fu`, `print`, `pcall`, `pairs`, `ipairs`, `string`, `table`, `math`, `tostring`, `tonumber`, `error`. No `io`, `os.execute`, `require`, `dofile`.

## Review Focus

1. The helper isn't installed or has crashed → the script stops waiting after its timeout and tells Honza the helper didn't answer and to run `davinci-scripts install`; no clip is changed. Test: Task 5 `test_timeout_reports_helper_and_changes_nothing`.
2. Resolve is still writing a request when the helper looks → the helper leaves it until it has settled for 1 s. Test: Task 3 `test_serve_waits_for_settled_request`.
3. The analyser fails on one clip (no audio stream) → that result is an error timeline; the script reports the error for that clip and marks the others. Tests: Task 3 `test_serve_writes_error_timeline`, Task 5 `test_error_result_is_reported_and_other_clips_marked`.
4. Honza has his own marker on a planned frame → it stays, the planned one is skipped and counted. Test: Task 5 `test_apply_keeps_foreign_marker`.
5. Importing a result switches Resolve's current timeline → the temporary timeline is deleted and the previous current timeline restored, also when applying the markers fails. Test: Task 5 `test_temp_timeline_deleted_and_current_restored`.

---

### Task 1: Helper package: marker planning and requests

**Implementer:** cheap

**Files:**
- Move: `src/davinci_scripts/resolve/markers.py` → `src/davinci_scripts/helper/markers.py`, and `tests/test_resolve_markers.py` → `tests/test_helper_markers.py`
- Create: `src/davinci_scripts/helper/__init__.py` (empty), `src/davinci_scripts/helper/requests.py`, `tests/test_helper_requests.py`
- Delete: `src/davinci_scripts/resolve/` (whole package), `resolve/Utility/Beat Markers.py`, `tests/test_resolve_run.py`, `tests/fake_resolve.py`, and the tests in `tests/test_install.py` that import `davinci_scripts.resolve` (the rest of `test_install.py` is rewritten in Task 4; keep its remaining tests passing for now)

**Interfaces:**
- Produces, in `davinci_scripts.helper.markers`: `Marker`, `plan_markers(analysis: dict, fps: float, frames: int) -> list[Marker]` and `parse_fps(value: str) -> float`, unchanged apart from the table below. `pick_clips` and `summary_line` are deleted, with their tests. New: `analysis_note(analysis: dict) -> str`.
- Produces, in `davinci_scripts.helper.requests`:
  - `Request` frozen dataclass: `stem: str`, `run: str`, `index: int`, `clip_fps: str`, `frames: int`, `timeline_fps: str`. The frame rates are Resolve's strings, with spaces restored.
  - `parse_stem(stem: str) -> Request`: raises `ValueError` on anything that doesn't match the stem format exactly.
  - `media_path(csv_bytes: bytes) -> Path`: the CSV is UTF-16 with a BOM, comma-separated, with a header row and exactly one data row. It returns `Path(row["Clip Directory"]) / row["File Name"]`. Raises `ValueError` if the header lacks either column, if there isn't exactly one data row, or if a value is empty.

- [x] **Step 1: Move the files and delete the old runner.** Do it with `git mv` and `git rm`. Fix the imports in the moved test, and delete the tests of `pick_clips`, `summary_line` and `run`.

- [x] **Step 2: Write the failing tests**

```python
# tests/test_helper_markers.py (added)
@pytest.mark.parametrize(
    "value, expected",
    [
        ("24", 24.0),
        ("30", 30.0),
        ("50", 50.0),
        ("60", 60.0),
        ("29.97", 30000 / 1001),
        ("59.94", 60000 / 1001),
        ("59.94 DF", 60000 / 1001),
    ],
)
def test_parse_fps_standard_rates(value, expected):
    assert parse_fps(value) == pytest.approx(expected)


def test_parse_fps_unknown_raises():
    with pytest.raises(ValueError):
        parse_fps("24.0")


def test_analysis_note_with_meter():
    result = analysis(
        level("beat", [1.0]),
        level("bar", [], skipped=[(60.0, 75.0)]),
        level("half-phrase", []),
        level("phrase", []),
    )  # meter 4
    assert analysis_note(result) == "meter 4; skipped bar 1:00–1:15"


def test_analysis_note_without_bars():  # meter None
    assert analysis_note(no_bars_result) == "no bars found"


# tests/test_helper_requests.py
def test_parse_stem():
    assert parse_stem("ab12-cd__2__29.97-DF__2352__24") == Request(
        "ab12-cd__2__29.97-DF__2352__24", "ab12-cd", 2, "29.97 DF", 2352, "24"
    )


@pytest.mark.parametrize(
    "stem",
    [
        "ab__0__24__10__24",
        "ab__1__24__10",
        "ab_x__1__24__10__24",
        "ab__1__24 DF__10__24",
        "ab__1__24__-1__24",
    ],
)
def test_parse_stem_rejects(stem): ...  # ValueError


def test_media_path():
    data = "﻿File Name,Clip Directory,Duration TC\nsong.wav,/media/music,00:01:00:00\n".encode(
        "utf-16-le"
    )
    assert media_path(data) == Path("/media/music/song.wav")


def test_media_path_rejects_missing_column_and_extra_rows(): ...  # ValueError for each
```

Use the existing `analysis_builders` helpers. Extend them if they can't express `skipped` or a `None` meter.

- [x] **Step 3: Run them.** `uv run pytest tests/test_helper_markers.py tests/test_helper_requests.py -v`. Expected: FAIL.

- [x] **Step 4: Implement**
  - `FPS_VALUES` gains `16`, `18`, `24`, `29.97`, `30`, `47.952`, `48`, `50`, `59.94`, `59.94 DF`, `60`, `72`, `95.904`, `96`, `100`, `119.88` and `120`. The fractional ones are `n * 1000 / 1001` with n = 24, 30, 48, 60, 96 or 120.
  - `analysis_note` is the bars part of the old `summary_line`: `"no bars found"` when the meter is `None`, otherwise `"meter <m>; skipped <spans or 'none'>"`.
  - `media_path` decodes with `"utf-16"` and parses with `csv.DictReader`.

- [x] **Step 5: Run the whole suite and the linters.** `uv run pytest && uv run ruff check && uv run ruff format --check`. Expected: all pass, clean.

- [x] **Step 6: Commit** "Helper package: marker planning moved from the Resolve runner, request parsing"

---

### Task 2: OTIO result files

**Implementer:** cheap

**Files:**
- Create: `src/davinci_scripts/helper/otio.py`, `tests/test_helper_otio.py`

**Interfaces:**
- Consumes: `Marker` (Task 1)
- Produces, in `davinci_scripts.helper.otio`:
  - `SUMMARY = "davinci-scripts:summary"`, `ERROR = "davinci-scripts:error"`
  - `marker_timeline(markers: list[Marker], summary: str, frames: int, rate: float) -> dict`
  - `error_timeline(message: str, rate: float) -> dict`

The output copies the shape Resolve itself exports, which was verified to import:
- a `Timeline.1` with `global_start_time` = `RationalTime.1(rate, 3600 * round(rate))`;
- `tracks` is a `Stack.1` holding one `Track.1` of kind `Video`, named `Video 1`, with a single `Gap.1` lasting `gap` frames;
- the markers are `Marker.2` entries on the **stack**, each with `color` `"RED"`, `marked_range` = start `frame`, duration 1, both at `rate`, and `metadata: {"Resolve_OTIO": {"Keywords": [], "Note": note}}`.

In `marker_timeline`, the planned markers come first. The summary marker goes at frame `frames` (one past the clip's last frame), and the gap lasts `frames + 1`. In `error_timeline`, the error marker is the only marker, at frame 0, and the gap lasts 1 frame.

- [x] **Step 1: Write the failing tests**

```python
def test_marker_timeline_markers_and_summary():
    t = marker_timeline([Marker(25, "Red", "Phrase 1", "phrase, confidence 0.50", "phrase")],
                        "meter 4; skipped none", frames=100, rate=24.0)
    markers = t["tracks"]["markers"]
    assert [(m["name"], m["marked_range"]["start_time"]["value"], m["metadata"]["Resolve_OTIO"]["Note"])
            for m in markers] == [("Phrase 1", 25, "phrase, confidence 0.50"),
                                  (SUMMARY, 100, "meter 4; skipped none")]
    assert all(m["marked_range"]["start_time"]["rate"] == 24.0 for m in markers)
    gap = t["tracks"]["children"][0]["children"][0]
    assert gap["OTIO_SCHEMA"] == "Gap.1" and gap["source_range"]["duration"]["value"] == 101
    assert t["global_start_time"] == {"OTIO_SCHEMA": "RationalTime.1", "rate": 24.0, "value": 86400}

def test_marker_timeline_fractional_rate_start():  # rate 30000/1001 → global start value 108000
def test_error_timeline(): ...  # one marker, name ERROR, frame 0, note == message; gap 1
def test_timeline_is_json_serialisable(): ...  # json.dumps works on both
```

- [x] **Step 2: Run them.** `uv run pytest tests/test_helper_otio.py -v`. Expected: FAIL.

- [x] **Step 3: Implement both functions.** They're pure and return plain dicts.

- [x] **Step 4: Run the suite and the linters.** Expected: pass, clean.

- [x] **Step 5: Commit** "Helper: OTIO result timelines"

---

### Task 3: `davinci-scripts serve`

**Implementer:** sonnet (timing around half-written requests and the loop's exit condition need care)

**Files:**
- Create: `src/davinci_scripts/helper/serve.py`, `tests/test_helper_serve.py`
- Modify: `src/davinci_scripts/cli.py` (add the `serve` command), `tests/test_cli.py`

**Interfaces:**
- Consumes: `parse_stem`, `media_path`, `Request` (Task 1); `plan_markers`, `parse_fps`, `analysis_note` (Task 1); `marker_timeline`, `error_timeline` (Task 2); `cli._analysis(path, use_cache=True)` (existing)
- Produces, in `davinci_scripts.helper.serve`:
  - `ROOT = Path.home() / "Movies" / "davinci-scripts"`
  - `result_for(request: Request, csv_bytes: bytes, analyse: Callable[[Path], dict]) -> dict`: pure apart from calling `analyse`. It returns `marker_timeline(plan_markers(analysis, parse_fps(clip_fps), frames), analysis_note(analysis), frames, parse_fps(timeline_fps))`. When any step raises (`ValueError`, `AudioError`, `CacheError`, `OSError`), it returns `error_timeline(str(error), rate)`. Here `rate` is the parsed timeline rate, or 24.0 if that's what failed to parse; this is an explicit fallback, only so the message can still reach Honza.
  - `serve(root: Path, analyse, clock=time.time, sleep=time.sleep, settle=1.0, poll=0.5, keep=86400.0) -> int`: creates `requests/` and `results/` if missing. It deletes results older than `keep`. Then it loops: it handles every `requests/*.csv` whose mtime is at least `settle` seconds old, writing `results/<stem>.otio` (JSON, via `<stem>.otio.tmp` and `os.replace`) and deleting the request. It sleeps `poll` while unsettled requests remain, and returns the number handled once `requests/` holds no `.csv`. A file whose stem doesn't parse gets an error result named after its stem, so the script hears about it.
- CLI: `davinci-scripts serve` calls `serve(ROOT, lambda p: _analysis(p, use_cache=True))` and prints `handled <n> request(s)`.

- [x] **Step 1: Write the failing tests** (fake `analyse`, `tmp_path` as the root, and a fake clock that `sleep` advances)

```python
def test_serve_handles_request(tmp_path):  # one settled request → result OTIO with planned markers + summary; request deleted; returns 1
def test_serve_waits_for_settled_request(tmp_path):  # request mtime == clock(); serve sleeps, then handles it after the clock passes settle
def test_serve_writes_error_timeline(tmp_path):  # analyse raises AudioError("no audio stream") → result has only the ERROR marker with that note
def test_serve_bad_stem_gets_error_result(tmp_path):  # requests/garbage.csv → results/garbage.otio is an error timeline
def test_serve_deletes_old_results_only(tmp_path):  # results older than keep removed, newer kept
def test_serve_never_leaves_tmp_files(tmp_path):  # no *.tmp in results after a run
def test_cli_serve(monkeypatch): ...  # serve() patched; prints "handled 2 request(s)"
```

- [x] **Step 2: Run them.** `uv run pytest tests/test_helper_serve.py tests/test_cli.py -v`. Expected: FAIL.

- [x] **Step 3: Implement `result_for`, `serve` and the CLI command.**

- [x] **Step 4: Run the suite and the linters.** Expected: pass, clean.

- [x] **Step 5: Manual check.** Write a request by hand into a temporary root, for the synthetic `synth_song` WAV made by `tests/synth.py` (CSV in UTF-16 as Resolve writes it, stem `test__1__24__2352__24`). Run `serve` on it from a Python one-liner and look at the resulting OTIO: it should have markers and a summary. Remove the temporary root afterwards.

- [x] **Step 6: Commit** "Helper: serve requests from the shared folder"

---

### Task 4: `davinci-scripts install` for the sandbox

**Implementer:** sonnet (launchctl and the removal of old links touch the real system; idempotence matters)

**Files:**
- Modify: `src/davinci_scripts/install.py` (rewrite), `src/davinci_scripts/cli.py` (the `install` command prints the steps), `tests/test_install.py` (rewrite)

**Interfaces:**
- Consumes: `ROOT` (Task 3); the Lua script path `resolve/Utility/Beat Markers.lua`, whose content comes in Task 5. Create it here as a placeholder holding one comment line, so the install has something to copy.
- Produces, in `davinci_scripts.install`:
  - `LABEL = "davinci-scripts.serve"`, `UV`, `LOG = Path.home() / "Library/Logs/davinci-scripts.log"`, `AGENTS = Path.home() / "Library/LaunchAgents"`, `RESOLVE_SCRIPTS` (the container path from Global Constraints), `OLD_SCRIPTS = Path.home() / "Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts/Utility"`
  - `agent_plist(repo: Path, root: Path, log: Path) -> dict`, pure. It returns `Label`; `ProgramArguments` `[UV, "run", "--project", str(repo), "davinci-scripts", "serve"]`; `WatchPaths` `[str(root / "requests")]`; `StandardOutPath` and `StandardErrorPath` `str(log)`; `EnvironmentVariables` `{"PATH": "/opt/homebrew/bin:/usr/bin:/bin"}`; `ThrottleInterval` `1`.
  - `old_links(old_scripts: Path, repo: Path) -> list[Path]`: in `old_scripts`, the entries `davinci-scripts` and `Beat Markers.py` that are symlinks resolving into `repo`. Anything else is left alone.
  - `install(repo: Path, root: Path = ROOT, agents: Path = AGENTS, old_scripts: Path = OLD_SCRIPTS, run=subprocess.run) -> list[str]`, I/O. It:
    1. creates `root/requests` and `root/results`;
    2. copies the Lua script to `root / "Beat Markers.lua"`, overwriting;
    3. writes the plist with `plistlib`;
    4. runs `launchctl bootout gui/<uid>/davinci-scripts.serve`, ignoring a non-zero exit, because "not loaded" is the expected case on a first install;
    5. runs `launchctl bootstrap gui/<uid> <plist>` with `check=True`;
    6. unlinks `old_links`;
    7. runs `open -R <root/Beat Markers.lua>` and `open <RESOLVE_SCRIPTS>`.

    It returns the lines to print: what it did, then the manual step ("In the Finder windows, Option-drag *Beat Markers.lua* into the *Utility* folder (create it if missing), then restart DaVinci Resolve.").

- [x] **Step 1: Write the failing tests** (`tmp_path` for all folders, a recording fake `run`)

```python
def test_agent_plist(): ...  # exact dict as above
def test_install_creates_folders_copies_script_writes_plist(tmp_path): ...
def test_install_runs_launchctl_and_open_in_order(
    tmp_path,
): ...  # bootout, bootstrap, open -R, open
def test_install_survives_bootout_failure(
    tmp_path,
): ...  # bootout returncode 3 → continues
def test_install_twice_is_fine(tmp_path): ...
def test_old_links_only_repo_symlinks(
    tmp_path,
): ...  # link into repo → listed; link elsewhere, real file → not
```

- [x] **Step 2: Run them.** Expected: FAIL.

- [x] **Step 3: Implement.** Also update the `install` command's docstring and output in `cli.py`.

- [x] **Step 4: Run the suite and the linters.** Expected: pass, clean.

- [x] **Step 5: Commit** "Install: shared folder, launchd helper, Finder handoff for the Lua script"

---

### Task 5: The Lua menu script

**Implementer:** sonnet (Lua 5.1 against Resolve's API, with fakes in Lua; the flow has several failure paths)

**Files:**
- Modify: `resolve/Utility/Beat Markers.lua` (replace the placeholder), `pyproject.toml` (dev dependency `lupa`)
- Create: `tests/fake_resolve.lua`, `tests/test_lua_script.py`

**Interfaces:**
- Consumes: the stem format, special marker names, `customData`, names and colours (Global Constraints). The result file contents are fixed by Task 2.
- Produces: `Beat Markers.lua`. When loaded with the global `BEAT_MARKERS_TEST` set to true, it returns a table `M` and runs nothing. Otherwise it calls `M.main()`. `M` contains:
  - `M.pick_clips(page, timeline_items, pool_items) -> list`: on `"edit"` and `"cut"`, it maps a non-empty timeline selection through `GetMediaPoolItem()`; otherwise it takes the pool selection. It drops `nil`s and duplicates by `GetUniqueId()`.
  - `M.stem(run, index, clip_fps, frames, timeline_fps) -> string`: spaces in the frame rates become `-`.
  - `M.color_for(name) -> string`: it calls `error()` on an unknown name.
  - `M.read_result(markers) -> {planned = {{frame, name, note}...}, summary = string|nil, err = string|nil}`, from a `GetMarkers()` table.
  - `M.apply(clip, planned) -> added (table level → count), skipped_foreign (number)`. It deletes markers whose `customData` is the tag (`DeleteMarkerAtFrame`), skips frames holding another marker, and calls `AddMarker(frame, color_for(name), name, note, 1, TAG)`; a `false` return raises. The counts are keyed `beat`, `bar`, `half-phrase`, `phrase`.
  - `M.summary_line(name, added, summary, skipped_foreign) -> string`, e.g. `clip.wav: beat 120, bar 30, phrase 4; meter 4; skipped none; 1 foreign marker skipped`.
  - `M.run(resolve, env) -> {lines...}`. `env` holds `root` (string, ends with `/`), `fileexists(path)`, `wait(seconds)`, `uuid()`, `timeout` (600) and `poll` (0.5). The flow:
    1. pick the clips; if there are none, return `{"Select clips in the Media Pool or on the timeline first."}`;
    2. remember the current timeline;
    3. export one request per clip with a file path (a clip without one gets `"<name>: skipped, it has no file"`);
    4. wait until every result exists or `timeout` has passed. On a timeout, return the lines so far plus `"The helper didn't answer within 10 minutes. Run 'uv run davinci-scripts install' in the repo, and check ~/Library/Logs/davinci-scripts.log."`, without importing anything;
    5. for each result, import it with `ImportTimelineFromFile(path, {timelineName = "davinci-scripts " .. stem})`, read it, apply it, then delete the temporary timeline and restore the remembered one. The delete and restore run even if applying raises (use `pcall`), and that clip's error becomes its line;
    6. return one line per clip.
  - `M.main()`: builds `env` from `bmd` (`createuuid` with characters outside `[%w%-]` stripped). It runs `M.run(resolve, env)` under `pcall`, and shows the lines in a UI Manager window (`fu.UIManager` and `bmd.UIDispatcher`: a window with a read-only text box and an OK button), falling back to `print` if any part of that fails.

- [x] **Step 1: Add `lupa` to the dev group** (`uv add --dev lupa`). Write `tests/fake_resolve.lua` with Lua fakes:
  - `FakeClip` (`GetName`, `GetUniqueId`, `GetClipProperty` for `File Path`/`FPS`/`Frames`, `GetMarkers`, `AddMarker`, `DeleteMarkerAtFrame`, one marker per frame);
  - `FakeTimelineItem`;
  - `FakeTimeline` (`GetSelectedClips`, `GetMarkers`, `GetName`);
  - `FakeMediaPool` (`GetSelectedClips`; `ExportMetadata(path, clips)` records the path in a fake file system table; `ImportTimelineFromFile(path, opts)` returns a `FakeTimeline` whose markers the test registered for that path, and makes it current; `DeleteTimelines`);
  - `FakeProject` (`GetMediaPool`, `GetCurrentTimeline`, `SetCurrentTimeline`, `GetSetting("timelineFrameRate")`);
  - `FakeResolve` (`GetProjectManager():GetCurrentProject()`, `GetCurrentPage`).
  
  A fake `env` whose `wait` runs a test-supplied "helper" function, which creates results in the fake file system.

- [x] **Step 2: Write the failing tests** in `tests/test_lua_script.py`. They load `tests/fake_resolve.lua` and the script into one `lupa.lua51.LuaRuntime`, with `BEAT_MARKERS_TEST = true`.

```python
def test_pick_clips_timeline_on_edit_page_pool_elsewhere(): ...
def test_pick_clips_drops_duplicates_and_nil(): ...
def test_stem():
    assert M.stem("ab", 2, "29.97 DF", "2352", "24") == "ab__2__29.97-DF__2352__24"


def test_color_for_names(): ...  # Beat→Cream, Bar 3→Sky, 4 bars→Yellow, Phrase 2→Red; "Other" raises
def test_read_result_splits_summary_and_error(): ...
def test_apply_replaces_own_markers(): ...  # old tagged markers gone, new ones added with colours, counts by level
def test_apply_keeps_foreign_marker(): ...  # Honza's marker on frame 25 unchanged; skipped_foreign == 1
def test_run_nothing_selected(): ...
def test_run_marks_clip_end_to_end(): ...  # request path == root.."requests/<stem>.csv"; result imported; markers on clip; line has counts and summary
def test_run_skips_clip_without_file(): ...
def test_timeout_reports_helper_and_changes_nothing(): ...  # helper never answers → helper line, no ImportTimelineFromFile call, clip markers unchanged
def test_error_result_is_reported_and_other_clips_marked(): ...
def test_temp_timeline_deleted_and_current_restored(): ...  # also when AddMarker returns false
```

- [x] **Step 3: Run them.** `uv run pytest tests/test_lua_script.py -v`. Expected: FAIL.

- [x] **Step 4: Implement `Beat Markers.lua`.** Keep `main`'s UI code small; it can only be tested in Resolve.

- [x] **Step 5: Run the suite and the linters.** Expected: pass, clean.

- [x] **Step 6: Commit** "Lua menu script: requests, wait, import results as markers"

---

### Task 6: README, issues, leftovers

**Implementer:** cheap

**Files:**
- Modify: `README.md`, `docs/issues/frame-rates-unverified.md`, `docs/issues/install-in-resolve-unverified.md`
- Delete: the empty `resolve/Utility` leftovers, if any besides `Beat Markers.lua`

- [x] **Step 1: README.** Keep the Beat Markers section's description of what the script does. Change:
  - **Install:** needs uv and ffmpeg from Homebrew; run `uv sync` and `uv run davinci-scripts install`; in the two Finder windows that open, Option-drag *Beat Markers.lua* into *Utility* (create it if missing); restart Resolve. After updating the repo, run `install` again and drag the script again.
  - **Use:** select the clips, then *Workspace → Scripts → Beat Markers*. A window shows one line per clip. The first run downloads the model and can take a few minutes; Resolve may not respond meanwhile.
  - One sentence: it works with the free Resolve from the Mac App Store, and it keeps its working files in `~/Movies/davinci-scripts`.
  - Brief, no implementation details.
- [x] **Step 2: Issues.**
  - `frame-rates-unverified.md`: the table now has the standard rates; still unverified against what Resolve really returns, and in particular for audio-only clips and for the project's `timelineFrameRate`.
  - `install-in-resolve-unverified.md`: replace its content with what's still unverified in Resolve: whether frames survive the OTIO import when the clip rate differs from the project rate; whether the UI Manager window works in the free build; whether `launchd` can read media in protected folders.
- [x] **Step 3: Run the suite and the linters.** Expected: pass, clean.
- [x] **Step 4: Commit** "README and issues for the sandboxed Resolve"

---

### Task 7: Check in Resolve (Honza)

**Implementer:** Honza, guided by the main session. Not for a subagent.

- [x] Run `uv run davinci-scripts install`, drag the script, restart Resolve.
- [x] In the test project, select `synth-8bar.wav` in the Media Pool and run *Beat Markers*: a window appears (or nothing does: then note it), and markers appear on the clip in the four colours, with bars every 4 beats and phrases every 8 bars.
- [x] Note the clip's `FPS`, `Frames` and the project's `timelineFrameRate`. They're visible in the request file names in `~/Library/Logs/davinci-scripts.log` or the result names.
- [x] Add a marker by hand, run the script again: the marker stays, nothing is duplicated.
- [x] Put the MP4 on a timeline on the Edit page, select it there, run the script: its Media Pool clip gets markers.
- [x] Then delete the test project, update this plan's status, the ledger and the issues, and move `.test-media/Probe.lua` and `HANDOUT.md` to the Trash.
