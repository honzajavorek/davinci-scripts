# Beat markers in the sandboxed, free Resolve

Revises `2026-12-17-beat-markers-design.md`. Intent, goals, marker levels, colours, names, the analyser and its output stay as they are. What changes is how the script reaches Resolve, because the original design can't run on Honza's Resolve. Honza delegated the decisions here; he hasn't reviewed them.

## Why

Found while checking the first design in Resolve. Sources for the 21.1 change:

- [Blackmagic forum: v21.1 Advanced scripting now requires DaVinci Resolve Studio](https://forum.blackmagicdesign.com/viewtopic.php?t=239905&p=1233667)
- [davinci-resolve-mcp#203: Python scripts never list, a Lua canary works](https://github.com/samuelgursky/davinci-resolve-mcp/issues/203)
- [DaVinci Resolve Club: what Free 21.1 still runs](https://davinciresolveclub.com/davinci-resolve-scripting-api/)

What it means:

- The free Resolve 21.1+ doesn't list Python scripts in *Workspace → Scripts*. Lua scripts still run.
- Honza's Resolve is the free Mac App Store build (21.2.1), which is sandboxed. Homebrew has no cask for Resolve and Honza won't install it another way, so this build is the target.
- Its Lua has no `io`, `require`, `dofile`, `os.execute` or `io.popen`. `bmd.copyfile` fails because it's built on `io`. `bmd.fileexists`, `bmd.wait`, `bmd.createuuid`, `loadstring` and `pcall` work.
- The Resolve API works from a menu script. `MediaPool:ExportMetadata(path, clips)` writes a UTF-16 CSV (with `Clip Directory` and `File Name`). `MediaPool:ImportTimelineFromFile(path, {timelineName})` imports an OTIO file. `Timeline:GetMarkers()` then returns its markers with the frame, name and note as written. OTIO colours outside OTIO's own list (Cream, Sky) come back as Green.
- The sandbox lets Resolve read and write `~/Movies` and files picked in a dialog. Honza approved `~/Movies/.davinci-scripts/` as the one folder this tool uses there.
- Resolve scans `~/Library/Containers/com.blackmagic-design.DaVinciResolveLite/Data/Library/Application Support/Fusion/Scripts/` for menu scripts. macOS doesn't let other programs write there, so only Honza can put a file there, using Finder. Changed scripts are re-read on each run; new ones need a restart of Resolve.
- `print` from a menu script doesn't show in the Console (it does from the Console's own prompt).

## Design

The analyser can't run inside Resolve, so the work is split in two, and the two halves talk through files in `~/Movies/.davinci-scripts/`:

1. **Menu script** `resolve/Utility/Beat Markers.lua` (Lua 5.1, Resolve API only):
   1. Picks the clips as before: the timeline selection on the Edit or Cut page, otherwise the Media Pool selection. Duplicates are dropped by `GetUniqueId()`. If nothing is selected, it prints a line and stops (nobody sees it, see `docs/issues/script-failures-are-invisible.md`).
   2. For each clip with a file path, it writes a request: `ExportMetadata` of that one clip to `requests/<stem>.csv`. The stem carries what the helper needs and the CSV doesn't hold: a run id, the clip's index, the clip's `FPS` and the project's `timelineFrameRate`. Example: `3f2a…__1__29.97-DF__24.csv`. The frame count comes from the CSV's `Duration TC`. Spaces in frame rates become `-`.
   3. It waits for `results/<stem>.otio` for every request (polling with `bmd.wait`). The wait times out after 10 minutes, because the first run downloads the model. On a timeout it prints that the helper isn't answering (nobody sees it).
   4. For each result, it imports the OTIO as a temporary timeline, reads its markers, deletes the timeline, and applies the markers to the clip. It removes its own earlier markers (`customData` = `davinci-scripts:beats`) and skips frames that hold a marker of Honza's. The colour comes from the marker's name (`Beat` Cream, `Bar …` Sky, `4 bars` Yellow, `Phrase …` Red).
   5. It `print`s one line per clip. The free Resolve can't show script text, so the helper shows the notification with the marker counts per level and the analyser's note (meter, skipped stretches).

2. **Helper**, `davinci-scripts serve`, run by a `launchd` agent that watches `~/Movies/.davinci-scripts/requests/`:
   1. For each request (skipping files changed in the last second, which may still be written), it parses the stem and the CSV strictly.
   2. It analyses the file with the existing analyser and cache, and plans the markers with the existing `plan_markers` (frames at the clip's frame rate, the highest level per frame, nothing past the last frame).
   3. It writes `results/<stem>.otio`, through a temporary file and a rename, so the script never imports half a file. The OTIO declares the project's timeline frame rate, so that Resolve keeps the frame numbers as written. The markers sit on the timeline's stack, over one gap as long as the clip. Two special markers carry text for the script: `davinci-scripts:summary` (its note is the analyser's summary) and `davinci-scripts:error` (its note is the error message, and no other markers follow).
   4. It deletes the request. It keeps going until `requests/` stays empty. It deletes results older than a day.

3. **`davinci-scripts install`**: creates `~/Movies/.davinci-scripts/{requests,results}`, copies the Lua script to `~/Movies/.davinci-scripts/Beat Markers.lua`, writes and (re)loads the `launchd` agent, removes the links left by the first design's install, and opens two Finder windows: the copied script and Resolve's `Fusion/Scripts` folder. It then tells Honza to drag the script into `Utility` once (Option-drag) and to restart Resolve. It's safe to run twice. After a change to the Lua script, running it again and dragging the script again is enough.

The analyser package (`davinci_scripts.beats`) and the marker planning stay. The stdlib-only Python runner and the Python menu script go.

## Rejected

- **Telling Resolve to scan a folder in `~/Movies` by changing its `Scripts:` path map.** That would avoid the drag, but it's a hidden settings change that we haven't verified, and Resolve may reset it. Worth trying later.
- **No script at all, importing an OTIO file by hand.** That only produces timeline markers, not clip markers, and takes extra steps on every run.
- **Rewriting the analyser in Lua.** Not possible: the sandboxed Lua can't read files.

## Testing

- Python: pytest as before. The stem and CSV parsing, the OTIO building and the request handling are tested with temporary folders, and `serve` with a fake analyser.
- Lua: pytest runs the script with `lupa`'s Lua 5.1 runtime, against fake Resolve objects written in Lua. The script only calls `main` when it isn't loaded by the tests. The tests cover picking the clips, the request stem, the colours by name, replacing only its own markers, skipping Honza's markers, the error and summary markers, and the timeout.
- In Resolve, only Honza can run it. A short checklist in the plan covers what tests can't: the real `FPS` strings, frame numbers surviving the import when the clip rate differs from the project rate, `launchd` firing, and markers on an audio clip and on a video clip.

## Open risks

- `launchd` jobs may be denied access to media in macOS-protected folders (Desktop, Documents, Downloads). Media elsewhere, such as in `~/Movies`, is fine. If it bites, record it and tell Honza.
- Resolve may freeze its UI while the script waits. That's acceptable for a few seconds per clip; the first run takes longer.

## Found on the first run

Resolve 21.2.1 free, App Store build:

- Tables returned by Resolve's Lua API carry an extra entry, `__flags` (a number), for example on `MediaPool:GetSelectedClips()`. The script took it for a clip and crashed before writing any request.
- Opening a window through the UI Manager makes the free Resolve show its "You have reached a limitation" upgrade dialog. `print` from a menu script doesn't reach the Console, and `bmd.fprint` fails. The script can't show text in Resolve.
- For an audio clip, `GetClipProperty("Frames")` is empty, `FPS` is `24` and `Duration` is `00:01:38:00`. The exported metadata CSV has a `Duration TC` column.
- In the sandbox, `os.getenv("HOME")` is the container's `Data` folder, and its `Movies` leads to the real `~/Movies`.
- The project's `timelineFrameRate` is `24`.

Changes made:

- The Lua script reads only numeric keys of Resolve's tables, opens no window and only prints.
- The request stem drops the frame count: `<run>__<index>__<clip_fps>__<timeline_fps>`. The helper takes the frame count from `Duration TC` in the CSV (drop-frame aware).
- The helper shows one macOS notification per clip: the marker counts and summary, or the error. The result is written first, and a failing notification is only logged.
- The count of Honza's own markers that were skipped is only printed, so he no longer sees it.
- The shared folder is the hidden `~/Movies/.davinci-scripts`. Install trashes the old `~/Movies/davinci-scripts` when it holds only our files.
- The launchd agent runs `bin/davinci-scripts-helper`, so Login Items shows `davinci-scripts-helper` instead of `uv`.
