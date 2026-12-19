# Bars and phrases on real tracks

## Why

The first runs on real music, about 30 tracks in many genres (pop, soul, jazz, rock, hip hop, house, drum and bass, two long DJ mixes), showed:

- **Phrases almost never appear.** Only 3 or 4 tracks got any phrases. The finder takes one 4- or 8-bar offset per stretch of steady bars and needs the average change on that offset to beat the rest by a z-score of 1.0. Real songs change sound sparsely: many 8-bar boundaries don't change at all, and changes smear over a bar or two. Averaged over a whole song, the real boundaries disappear. The thresholds were tuned on synthetic songs only.
- **Half-time sections break the bar grid.** In breakdowns with a half-time feel (common in drum and bass, also elsewhere), the beat finder reports half the tempo, so a "bar" there is two real bars. Each switch breaks the steady run of bars, and phrases with it.
- **Beat markers aren't wanted.** Honza: "I need the bars, phrases, etc. I can hear beats if I need them. This program should save me time, not replace my hearing."

The goal: markers for cutting video on the music's structure. A regular bar grid with phrases every 8 bars helps even when the phrase phase is a best guess, as long as the note says how sure it is. No phrases at all helps nothing.

## Design

### No beat markers

The helper places bar, half-phrase (4 bars) and phrase markers only. The analysis still has the beat level, since bars are built from beats, and `davinci-scripts beats` still prints it.

### Half-time filled to the track's tempo

Before bars are judged, fill half-time stretches:

- The track's beat interval is the median interval between beats. A gap between two beats of 1.75–2.3 times that interval gets a beat in the middle.
- After that, a bar (between two downbeats) that holds exactly twice the track's usual beat count gets a downbeat at its middle beat. The usual count is the most common beat count per bar, after filling.
- A filled-in downbeat has no detector activation of its own, so it's confident when its beat count and length fit (the other two bar rules), without the activation rule.

Doubled tempo (beats twice too fast) isn't handled: not seen to cost bars on the real tracks.

### Phrases from the strongest changes

Per stretch of confident bars of at least 8 bars:

- Change at each bar: cosine distance between the mean features of the bar before and the bar itself (the same log-mel and chroma features as now). Robust z-score over the stretch: `(x − median) / (1.4826 × MAD)`, with a small floor on the MAD. Before the distance, each feature is z-scored over the stretch, and features that hardly vary (under 1% of their level) are left out.
- Peaks: bars whose z is positive and the highest within 2 bars either side.
- If no peak reaches z 1.5, the stretch has no clear structure: no phrases there, reported as skipped.
- Otherwise each peak votes its z for its position mod 8 in the stretch. Fold the votes to mod 4 and take the best position: half-phrases fall there every 4 bars. Phrases take whichever of that position and the one 4 bars later got more votes, every 8 bars.
- Confidence of the stretch: `(best − second best) / best` of the folded mod-4 votes; the level confidences are the bar-weighted mean over stretches, as now.

This replaces the 8-bar/4-bar offset scoring, `THRESHOLD`, the "half-way point must be quieter" rule and the 4-bar-only result.

### Checks

Synthetic fixtures reproduce each problem (half-time drums in a section; sparse, noisy section changes) and fail on the current code before the fix, per `AGENTS.md`. Then the real tracks are checked locally: bar coverage must not drop on any track, and most tracks must get phrases. Their results stay out of the repo.
