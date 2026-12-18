# Phrase and bar thresholds are tuned on synthetic audio only

`THRESHOLD`, `NOVELTY_FLOOR` and `CONFIDENCE_SCALE` in `beats/phrases.py`, and the bar rules in `beats/bars.py`, were set on generated songs. Clean 16-bar sections score about 1.05 against a threshold of 1.0, a thin margin, so real tracks may flip between phrases and nothing.

Try them on real tracks locally and retune. Results stay out of the repo (see `AGENTS.md`).
