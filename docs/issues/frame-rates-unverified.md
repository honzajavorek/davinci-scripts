# Frame rates are unverified in Resolve

`FPS_VALUES` in `src/davinci_scripts/helper/markers.py` lists the standard rates, with and without drop frame, as Resolve's `FPS` strings. Only `24` is verified so far, seen for an audio clip's `FPS` and for the project's `timelineFrameRate`. The other values are still unverified against what Resolve really returns. Unknown values must keep raising.
