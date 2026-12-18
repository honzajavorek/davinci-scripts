# Beat Markers: Fixes After the First Run in Resolve

**Status:** Done, checked in Resolve

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make *Beat Markers* work on the first real run, and do what Honza asked after it: a hidden shared folder, a properly named background helper, and README notes on the design.

**Architecture:** Same as `2026-12-18-beat-markers-sandbox.md`. Nothing new beyond a notification from the helper and a named launcher script.

**Spec:** `docs/superpowers/specs/2026-12-18-beat-markers-sandbox-design.md`, with these changes found on the first run (Resolve 21.2.1 free, App Store):

- **Root cause of the failed run:** tables returned by Resolve's Lua API carry an extra entry, `__flags` = a number (seen on `MediaPool:GetSelectedClips()`: `{[1] = MediaPoolItem, __flags = 4194304}`). The script took it for a clip and crashed before writing any request.
- Opening a window through the UI Manager makes the free Resolve show its "You have reached a limitation" upgrade dialog. `print` from a menu script doesn't reach the Console, and `bmd.fprint` fails. So the script can't show any text in Resolve itself.
- For an audio clip, `GetClipProperty("Frames")` is empty, `FPS` is `24` and `Duration` is `00:01:38:00`. The metadata CSV that the script already exports has a `Duration TC` column.
- In the sandbox, `os.getenv("HOME")` is `~/Library/Containers/com.blackmagic-design.DaVinciResolveLite/Data`, and its `Movies` leads to the real `~/Movies` (`bmd.fileexists` found the installed script there).
- The project's `timelineFrameRate` is `24`.

## Global Constraints

- Everything in the previous plan's Global Constraints still holds, with these changes:
  - the shared folder is `~/Movies/.davinci-scripts/` (hidden);
  - the request stem drops the frame count: `<run>__<index>__<clip_fps>__<timeline_fps>`;
  - the script shows nothing in Resolve, because the helper reports to Honza.
- Every function either computes or does I/O, not both. Parse strictly, fail loudly. Docstrings of one sentence end without a period.
- Confidentiality (`AGENTS.md`): no real song, artist, project or file name anywhere.

## Review Focus

1. A Resolve table with `__flags` (or any other non-numeric key) → it's ignored everywhere the script reads a list from Resolve: selections and markers. Test: Task 2 `test_resolve_tables_with_flags_are_read_as_lists`.
2. An audio clip with an empty `Frames` → the frame count comes from `Duration TC` in the CSV. Test: Task 1 `test_result_uses_duration_tc_for_frames`.
3. A drop-frame `Duration TC` (`29.97 DF`, `00:01:00;02`) → converted with the drop-frame rule. Test: Task 1 `test_frames_from_drop_frame_timecode`.
4. The notification can't be shown (`osascript` fails) → the result is still written and the failure is logged. Test: Task 1 `test_notification_failure_does_not_lose_result`.
5. The helper started by `launchd` appears in Login Items under a name that says what it is, not `uv`. Checked by Honza in System Settings (Task 4).

---

### Task 1: Helper: frames from the CSV, hidden folder, notifications

**Implementer:** sonnet (timecode rules and the request contract change)

**Files:** `src/davinci_scripts/helper/requests.py`, `src/davinci_scripts/helper/serve.py`, a new `src/davinci_scripts/helper/notify.py`, and their tests

- `parse_stem` accepts `<run>__<index>__<clip_fps>__<timeline_fps>` only. `Request` loses `frames`.
- `media_path` becomes `clip_info(csv_bytes) -> ClipInfo`. `ClipInfo` is a frozen dataclass with `path: Path` and `duration_tc: str`. It requires the `Clip Directory`, `File Name` and `Duration TC` columns, non-empty.
- `frames_from_timecode(tc: str, fps_name: str) -> int` goes in `markers.py`. Non-drop `HH:MM:SS:FF` counts at the nominal rate, `round(rate)`. Drop-frame (`;` before the frames, or an fps name ending in ` DF`) uses the standard rule: drop 2 frame numbers per minute at 29.97 DF, or 4 at 59.94 DF, except every tenth minute. Anything else raises `ValueError`. Tests: `00:01:38:00` at `24` → 2352; `00:00:01:00` at `23.976` → 24; `00:01:00;02` at `29.97 DF` → 1800; `00:10:00;00` at `29.97 DF` → 17982; a malformed TC raises.
- `result_for` takes the frames from `frames_from_timecode(info.duration_tc, request.clip_fps)`.
- `ROOT = Path.home() / "Movies" / ".davinci-scripts"`.
- `notify.py`: `message(name: str, timeline: dict) -> tuple[str, str]` is pure and returns a title and a body.
  - On success, the title is `Beat Markers: <file name>`, and the body has the counts of planned markers per level (`beat 196, bar 49, half-phrase 6, phrase 6`) and the summary note.
  - On an error, the title is `Beat Markers failed: <file name>`, and the body is the error text.
  - `show(title, body, run=subprocess.run) -> None` runs `osascript -e 'display notification <body> with title <title>'`, quoting both as AppleScript strings with backslash and double quote escaped.
- `serve` shows one notification per handled request, after writing the result. A failing `show` is logged to stderr and doesn't stop anything. The file name comes from the CSV, or the stem when the CSV didn't parse.
- [x] Failing tests first (including Review Focus 2–4), then the implementation; full suite and ruff; commit "Helper: frames from Duration TC, hidden shared folder, notifications".

### Task 2: Lua script: ignore extra keys, new stem, no window

**Implementer:** sonnet (Lua 5.1 against fakes; the table shape is the root cause, so the fakes must reproduce it)

**Files:** `resolve/Utility/Beat Markers.lua`, `tests/fake_resolve.lua`, `tests/test_lua_script.py`

- Fakes: every table a fake Resolve object returns (selections, `GetMarkers`) also carries `__flags = 4194304`. Write the test first and watch the current script crash on it.
- A single helper reads Resolve tables. For a list (selections), it takes only number keys, in ascending order. For markers, it takes only number keys, which are frames. Everything else is ignored.
- `M.stem(run, index, clip_fps, timeline_fps)`: there's no frame count any more. Clips are no longer asked for `Frames`.
- `M.ROOT_SUFFIX = "/Movies/.davinci-scripts/"`. The cross-language test against `serve.ROOT` stays.
- `main` doesn't open a window and doesn't use `fu.UIManager` or `bmd.UIDispatcher`. It `print`s its lines, which is harmless where it isn't shown. The helper's notification is what Honza sees. A clip's apply-side outcome (markers skipped because Honza's own are there, import failures) is printed only.
- Update the cross-language tests in `test_lua_script.py` (stem round trip, `color_for`) to the new stem.
- [x] Failing tests first (Review Focus 1), then the implementation; full suite and ruff; commit "Lua script: ignore Resolve's __flags, stem without frames, no window".

### Task 3: Install: a named launcher, the hidden folder

**Implementer:** sonnet (touches launchd setup; tests only, never the real install)

**Files:** a new `bin/davinci-scripts-helper`, `src/davinci_scripts/install.py`, `tests/test_install.py`

- `bin/davinci-scripts-helper` is an executable POSIX `sh` script. It finds the repo as the parent of its own folder and runs `exec /opt/homebrew/bin/uv run --project "$repo" davinci-scripts serve`. Login Items shows the executable's name, so the user sees "davinci-scripts-helper" instead of "uv".
- `agent_plist`: `ProgramArguments` = `[str(repo / "bin" / "davinci-scripts-helper")]`. The other keys stay the same.
- The copied Lua script and the folders go to `~/Movies/.davinci-scripts/`, through `ROOT`.
- `install` also moves the folder left behind by the previous install, `~/Movies/davinci-scripts`, to the Trash with `/usr/bin/trash`, if it holds nothing but `Beat Markers.lua`, `requests/` and `results/`. Otherwise it leaves it and says so in a line.
- Tests: the plist, that the launcher script is executable and runs `uv` with the repo (check its text), and the old-folder handling (both cases), using a recording fake `run`.
- [x] Failing tests first, then the implementation; full suite and ruff; commit "Install: named launcher for the helper, hidden shared folder".

### Task 4: README, spec, issues

**Implementer:** cheap

**Files:** `README.md`, `docs/superpowers/specs/2026-12-18-beat-markers-sandbox-design.md`, `docs/issues/*.md`

- README (user's point of view, brief):
  - what happens when you run the script: a macOS notification per clip says what was marked, or what went wrong; nothing shows inside Resolve;
  - working files live in the hidden `~/Movies/.davinci-scripts`;
  - the background helper shows in *System Settings → General → Login Items* as `davinci-scripts-helper`;
  - add a short "Why it works this way" section with 4–6 bullets:
    - the free Resolve stopped running Python scripts from its menu in 21.1, so the menu script is Lua;
    - the App Store build is sandboxed, so its Lua can't run programs or read files, and the analysis runs in a helper outside Resolve that it talks to through files in `~/Movies`, the one folder the sandbox allows;
    - macOS doesn't let other programs write into Resolve's scripts folder, hence the drag;
    - the free Resolve blocks script windows, hence the notification.
- Spec: append a short "Found on the first run" section with the facts listed at the top of this plan, and the changes made.
- Issues:
  - `frame-rates-unverified.md`: `24` is now seen for an audio clip and the project. Keep the rest.
  - `install-in-resolve-unverified.md`: drop the `HOME` bullet, which is verified now, and the UI Manager bullet, which is answered: it's blocked. Keep the rest.
- [x] Commit "README: notifications, hidden folder, why it works this way".

### Task 5: Check in Resolve (Honza)

- [x] `uv run davinci-scripts install`, drag the script again, restart Resolve. Login Items shows `davinci-scripts-helper`.
- [x] Run *Beat Markers* on `synth-8bar.wav`: a notification appears, and markers appear on the clip in the four colours.
- [x] Then continue with the remaining checks of the previous plan's Task 7.

Found in the check: markers go onto the Media Pool clip, so copies already on a timeline don't get them, while copies placed afterwards do (now in the README); beats ran on into a silent tail, fixed separately (no markers in silent or fading starts and ends). A 25 fps video clip in a 24 fps project got its markers at the right frames.
