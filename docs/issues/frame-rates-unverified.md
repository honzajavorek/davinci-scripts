# Frame rate strings are unverified

`parse_fps` in `src/davinci_scripts/resolve/markers.py` accepts only `25`, `23.976` and `29.97 DF`. These are guesses about what Resolve returns for a clip's `FPS` property. Clips at 24, 30, 50, 59.94, 60, non-drop 29.97 and audio-only clips will be logged as failed.

Check what Resolve really returns (plan Task 8) and extend the table. Unknown values must keep raising.
