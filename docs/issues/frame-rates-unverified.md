# Frame rates are unverified in Resolve

`FPS_VALUES` in `src/davinci_scripts/helper/markers.py` lists the standard rates, with and without drop frame, as Resolve's `FPS` strings. Verified so far: `24`, seen for an audio clip's `FPS` and the project's `timelineFrameRate`, and `25` for a video clip's `FPS`. The other values are still unverified against what Resolve really returns. Unknown values must keep raising.

Check a drop-frame video clip's real `FPS` string and its `Duration TC` together. The helper accepts a `;` in the timecode only when the `FPS` name ends in ` DF`, so if Resolve gives `29.97` with a `;` timecode, every drop-frame video clip fails with "No drop-frame timecode at 29.97".
