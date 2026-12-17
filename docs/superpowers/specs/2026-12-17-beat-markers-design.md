# Beat markers for DaVinci Resolve (free)

## Intent

DaVinci Resolve Studio can analyse a music clip and put a marker on every beat. The free version, which Honza uses, can't. This repo gives him the same thing as a script in Resolve's *Workspace → Scripts* menu: select a clip, run the script, and markers appear on the clip, colour-coded by how much the musical moment matters for cutting (beat, bar, 4-bar group, 8-bar phrase).

It's a personal tool for one Mac. It won't be shared, so it can rely on this machine's tools, paths and hardware (Apple M5, 32 GB RAM, Homebrew `uv` and `ffmpeg`).

The repo is meant to hold more Resolve scripts later, so it will be renamed from `davinci-beats` to `davinci-scripts` (see Repo layout).

## Goals

- Run on the selected clips. On the Edit or Cut page, the clips selected on the timeline (mapped to their Media Pool clips) win; if none are selected there, or on any other page, the Media Pool selection is used. This keeps a leftover Media Pool selection from getting markers by accident.
- Put the markers on the **Media Pool clip** (`MediaPoolItem`), so they show up everywhere that file is used.
- Four marker levels, each with its own colour:
  - **beat**: every beat;
  - **bar**: the first beat of every bar (downbeat). The meter is detected, not assumed to be 4/4. Where the downbeats are shaky (a pickup, an odd 2/4 bar, a tempo break), bar markers are left out for that stretch only, and the rest of the song keeps them;
  - **half-phrase**: a bar that starts a 4-bar group but not an 8-bar phrase (bars 5, 13, 21… in a song with 8-bar phrases, or every 4-bar start where the music supports only 4-bar grouping);
  - **phrase**: a bar that starts an 8-bar phrase (bars 1, 9, 17…).
  
  Bars, half-phrases and phrases are shown only for stretches where the analysis is confident; elsewhere they're left out. Beats are always shown.
- Running it again on the same clip replaces the markers it added before and never touches markers Honza added by hand.
- Install once: link the repo's scripts folder into Resolve's Scripts folder. After that, changes in the repo reach Resolve without reinstalling. Restarting Resolve, or reopening the Scripts menu, is fine if Resolve needs it to see new script files.
- Works on audio files and on video files with an audio track.

## Non-goals (MVP)

- Song parts (intro, verse, chorus, drop) with labels. Honza would love them, but they come later, with the same confidence rule as phrases. The design leaves room for them: the analysis output is a list of levels, and a fifth level is just one more entry.
- Timeline markers, or markers on timeline items.
- Any UI beyond the Scripts menu entry and messages in Resolve's Console (a dialog or settings are possible later).
- Making it portable to other machines, Windows or Linux.

## Anti-goals

- **Phrase markers that are wrong.** It's better to show no phrase markers than confident-looking ones that drift off the music. The same applies to bars: where downbeats are unreliable, leave them out and say so in the Console.
- Touching anything in Resolve it wasn't asked to touch: other clips, Honza's own markers, other projects.
- Setup that has to be repeated per project or per clip, or that breaks when the system Python updates.

## Constraints and findings

- Resolve 21.2.1 (free) is installed at `/Applications/DaVinci Resolve.app`. Since 21.1 it bundles its own Python 3.14 (`ResolvePython`) and runs menu scripts with it. `pip` isn't supported there, so the menu script must use only the standard library.
- Scripts in the Scripts menu come from subfolders of `~/Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts/`. Scripts under `Utility/` appear on every page; under `Edit/` only on the Edit page. That folder doesn't exist on this Mac yet, so the install step creates it.
- Resolve's README says "In DaVinci Resolve Studio, Preferences > System > General, you can configure external scripting." The free version may therefore refuse connections from a terminal (`ResolvePython` run from the shell). This decides how Resolve is tested (see Testing).
- Marker API: `MediaPoolItem.AddMarker(frameId, color, name, note, duration, customData)`, `GetMarkers()`, `DeleteMarkerByCustomData(customData)`, `GetClipProperty("File Path")`, `GetClipProperty("FPS")`. Selection: `MediaPool.GetSelectedClips()` and `Timeline.GetSelectedClips()` (21.0.4+), with `TimelineItem.GetMediaPoolItem()`. Marker frames are relative to the start of the clip, at the clip's frame rate. What frame rate an audio-only clip uses for its markers needs checking in Resolve.
- A frame can hold only one marker. A beat that is also a bar start gets one marker: the highest level wins.
- Markers can only be placed on whole frames, so times are rounded to the nearest frame.

## Approaches

1. **Chosen: a thin Resolve script plus a separate analyser.** The menu script (standard library only, run by Resolve's own Python) finds the selected clips and their file paths. It runs the analyser in this repo through `uv` as a subprocess, reads the JSON the analyser prints, and adds the markers. The analyser is a normal Python package in this repo with its own dependencies, managed by `uv`, so Resolve's Python is never touched. Picked because it's the only option that survives Python updates and needs no setup per project.
2. *Rejected:* one self-contained script that imports the analysis libraries inside Resolve. Resolve's bundled Python can't install packages, and pointing it at another Python breaks whenever that Python updates.
3. *Rejected:* an external tool that writes an EDL file of markers to import by hand. EDL import creates timeline markers, not clip markers, and it means extra steps every time.

**Beat and downbeat detection:** [`beat_this`](https://github.com/CPJKU/beat_this) (CPJKU, 2024). It's a neural model that finds beats and downbeats in any meter, runs on the CPU or Apple's GPU (MPS) through PyTorch, and is accurate. Its one-time download of a few hundred MB is acceptable. Alternatives considered: `madmom` (same job, but unmaintained and hard to install on current Python) and `librosa` (beats only, no downbeats, so bars would have to assume 4/4).

## Design

### Repo layout

- `pyproject.toml` with the `uv_build` build backend, one package `davinci_scripts` under `src/`. Python version as `beat_this` and PyTorch support it.
- `src/davinci_scripts/beats/`: the analyser (decode audio → beats and downbeats → phrases with confidence → JSON). A console script entry point, e.g. `davinci-scripts beats <file>`, prints the JSON on stdout.
- `resolve/Utility/`: the scripts that appear in Resolve's menu (e.g. `Beat Markers.py`). This folder is what gets linked into Resolve.
- An install command that links `resolve/Utility` into Resolve's Scripts folder (e.g. as `.../Fusion/Scripts/Utility/davinci-scripts`, if Resolve lists scripts in nested folders; otherwise one link per script). It should be safe to run twice.
- `tests/`, linting with `ruff`.
- `README.md`: brief user documentation (what the script does, how to install it, how to use it, what the colours mean).
- Renaming the folder and repo to `davinci-scripts`: Honza does the folder rename outside the session. agents-config's `repos.toml` already has an entry for `honzajavorek/davinci-scripts` with the `local` workflow, which takes effect once the repo has an `origin` with that name.

### Analyser output

One JSON object:

- `duration` in seconds;
- `meter`: the most common beats per bar;
- `levels`: a list of `{ "level": "beat" | "bar" | "half-phrase" | "phrase", "times": [...], "skipped": [{ "start": s, "end": s }, ...], "confidence": number }`, where `confidence` (0–1) is the level's overall score across the track. `times` are in seconds from the start of the file and contain only confident markers; `skipped` lists the stretches left out for lack of confidence, so the Resolve script can report them. Per-marker confidence may be added if useful (builder's call).

Decoding goes through `ffmpeg` to a mono WAV at the rate the model wants, so any container Resolve accepts works. Results are cached under `~/Library/Caches/davinci-scripts/`, keyed by the file's path, size and modification time, so re-running is instant.

### Bar confidence and phrase detection

Bar confidence: the model gives no calibrated downbeat confidence, so derive one locally, e.g. from the regularity of beats-per-bar and bar lengths around each downbeat and the strength of the model's downbeat activation. Stretches where it drops below a threshold are skipped (method and threshold are the builder's call).

Phrase and half-phrase starts are downbeats that begin an 8- or 4-bar group. Picking which bar is "bar 1" of the grouping and checking that the grouping holds needs a structural signal, e.g. a novelty curve from a self-similarity matrix of chroma/MFCC features, or energy changes, sampled at the downbeats. The method and the confidence threshold are the builder's call. The rule is fixed: show phrase markers only for stretches of the song where the grouping is supported by the music, and none elsewhere. Tests use synthetic tracks with clear changes every 8 bars (phrases on 1, 9, 17…, half-phrases on 5, 13…), with changes every 4 bars only (half-phrases only), with no structure (neither), and with a pickup or an odd bar in an otherwise steady song (bars skipped only around it).

### Resolve script

1. Get `resolve`, the current project and the selected clips: Media Pool selection first, otherwise the timeline selection mapped to Media Pool items. Nothing selected: say so in the Console and stop.
2. For each clip with a file path: run the analyser (absolute path to `uv`, `/opt/homebrew/bin/uv`, because Resolve's environment has no shell `PATH`), with `--project` pointing at the repo, found by resolving the script's own symlink.
3. Delete the markers this script added before. Each one carries `customData` = `davinci-scripts:beats`. Then add the new ones, converting seconds to frames at the clip's frame rate.
4. Print progress and a summary in the Console (markers per level, detected meter, what was skipped and why). Optionally a macOS notification when a long run finishes (builder's call).

Marker names and notes: name "Beat", "Bar 12", "4 bars", "Phrase 3"; the note carries the level's confidence. Duration 1 frame.

### Colours (Honza can change them later)

- beat: Cream
- bar: Sky
- half-phrase: Yellow
- phrase: Red

Kept in one place in the Resolve script.

### Testing

- **Analyser**: pytest with synthetic audio made in the tests (click tracks with known tempo and meter, including 3/4; a track with accented 8-bar sections; noise with no beat). Plus a manual check against a few real songs.
- **Resolve script**: its logic is separated from Resolve calls and tested against fake `MediaPoolItem`/`MediaPool` objects. The tests cover: selection by page and fallback, replacing only its own markers, converting seconds to frames, one marker per frame with the highest level winning, and errors when analysis fails.
- **In Resolve**: Claude tests it on this Mac only in a dedicated project (e.g. `davinci-scripts test`), with test media copied in for it, and never touches other projects, clips or settings. Switching projects closes the one Honza has open, so Claude asks before each Resolve session. If the free version allows terminal scripting, Claude drives it from `ResolvePython`. If not, Claude uses computer use (screenshots and clicks) to run the menu script and check the markers.

## Left to the builder

- The exact `beat_this` model checkpoint and device (MPS vs CPU), going by speed and accuracy on real songs.
- The phrase method and threshold, within the rule above.
- How the install command is provided (a script in `bin/`, a `mise` task, or a console script).
- Whether Resolve's Scripts menu follows symlinked folders. If it doesn't, fall back to small stub scripts that `exec` the repo files.
