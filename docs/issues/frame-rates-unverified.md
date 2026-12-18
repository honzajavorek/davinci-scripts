# Frame rates are unverified in Resolve

`FPS_VALUES` in `src/davinci_scripts/helper/markers.py` lists the standard rates, with and without drop frame, as Resolve's `FPS` strings. They are still unverified against what Resolve really returns, in particular for audio-only clips and for the project's `timelineFrameRate`. Unknown values must keep raising.
