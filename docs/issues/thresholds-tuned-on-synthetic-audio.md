# Phrase and bar thresholds were first tuned on synthetic audio

The bar rules in `beats/bars.py` and the phrase rules in `beats/phrases.py` (peak voting) were first set on generated songs. The phrase rules, the bar confidence and half-time handling have since been checked on real tracks locally, and bar coverage held while most tracks got phrases. Results stay out of the repo (see `AGENTS.md`).

Still a judgement call: the z 1.5 minimum for the strongest change in a stretch (`MIN_PEAK_Z`), and the cut-off for feature columns that hardly vary (`MIN_VARIATION`). Retune them if real tracks start flipping between phrases and nothing.

Known limits: on the sparse, noisy synthetic song some seeds still miss (one finds nothing, others land one or two bars late). A peak can also land one bar after a section start (a crash ringing on) or one before it (a fill), and the vote doesn't correct that. Check by ear on real tracks.
