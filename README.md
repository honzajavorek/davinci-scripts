# davinci-scripts

Scripts for DaVinci Resolve. They work with the free version, including the one from the Mac App Store, and run from its *Workspace → Scripts* menu.

## Beat Markers

Puts markers on the beats of a music clip, so you can cut to the music.

- **Cream**: every beat.
- **Sky**: the first beat of each bar.
- **Yellow**: the start of a 4-bar group that isn't an 8-bar phrase.
- **Red**: the start of an 8-bar phrase.

Where a frame gets more than one kind, the higher one shows. Bars and phrases are only marked where the music is clear enough to be sure of them. Anywhere else (a pickup, an odd bar, a tempo change, a noisy passage) they are left out, and the rest of the track keeps them. Beats are always marked. The window lists the stretches that were left out. Bar and phrase numbers count only the marked ones, so they can skip after an uncertain stretch.

Running the script again replaces its own markers and leaves the markers you added by hand alone.

The first run downloads the beat-detection model (a few hundred MB). It can take a few minutes, and Resolve may not respond meanwhile.

The working files are kept in `~/Movies/.davinci-scripts` (hidden).

## Install

Needs [uv](https://docs.astral.sh/uv/) and [ffmpeg](https://ffmpeg.org/) from Homebrew. Once, in the repo:

```sh
uv sync
uv run davinci-scripts install
```

It also starts a small background helper that does the analysis for the script.

Two Finder windows open. In them, Option-drag *Beat Markers.lua* into the *Utility* folder (create it if it's missing). Then restart DaVinci Resolve.

After updating the repo, run `uv run davinci-scripts install` again and drag the script again.

## Use

Select the clips in the timeline (Edit or Cut page), or in the Media Pool if nothing is selected in the timeline, then choose *Workspace → Scripts → Beat Markers*. A window shows one line per clip.
