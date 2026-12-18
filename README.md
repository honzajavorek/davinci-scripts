# davinci-scripts

Scripts for DaVinci Resolve (the free version works), run from its *Workspace → Scripts* menu.

## Beat Markers

Puts markers on the beats of a music clip, so you can cut to the music.

- **Cream**: every beat.
- **Sky**: the first beat of each bar.
- **Yellow**: the start of a 4-bar group that isn't an 8-bar phrase.
- **Red**: the start of an 8-bar phrase.

Where a frame gets more than one kind, the higher one shows. Bars and phrases are only marked where the music is clear enough to be sure of them. Anywhere else (a pickup, an odd bar, a tempo change, a noisy passage) they are left out, and the rest of the track keeps them. Beats are always marked. The Console lists the stretches that were left out. Bar and phrase numbers count only the marked ones, so they can skip after an uncertain stretch.

Select clips in the Media Pool, or on the Edit or Cut page select them on the timeline. Running the script again replaces its own markers and leaves the markers you added by hand alone.

The first run downloads the beat-detection model (a few hundred MB).

## Install

Needs [uv](https://docs.astral.sh/uv/) and [ffmpeg](https://ffmpeg.org/) from Homebrew. Once, in the repo:

```sh
uv sync
uv run davinci-scripts install
```

Then restart DaVinci Resolve.

## Use

Select the clips, then choose *Workspace → Scripts → davinci-scripts → Beat Markers*. A summary of each clip appears in *Workspace → Console*.
