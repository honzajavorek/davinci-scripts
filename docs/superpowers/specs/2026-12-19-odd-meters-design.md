# Odd meters

## Why

A real track in an odd meter (long sections of 7 beats a bar, one section in 4/4) got no bars and no phrases at all, though its beats and tempo were right:

- **The beat model assumes 4/4.** In sections of 7 it marks a downbeat every 4 beats, or on almost every beat. Most "bars" then hold 1 beat.
- **One-beat bars become the meter.** The usual beat count per bar was 1. So no bar matched it, and even the 4/4 section lost its bars.
- **Half-time filling makes it worse.** With a usual count of 1, any 2-beat bar counts as "twice the usual" and gets split into two 1-beat bars.

The sound itself shows the meter. Beat by beat, the music repeats most strongly every 7 beats in the 7-beat sections, by a wide margin. Across the other 32 real tracks, no section repeats every 5 or 7 beats (checked locally).

In the 7-beat sections the beat model's downbeat activation is highest on two beats of the cycle, 4 beats apart: the 4+3 feel of the riff. The true bar start (checked by ear) was the one that starts the 4-beat group, and it also had the higher activation.

## Design

### One-beat bars aren't bars

- The usual beat count per bar ignores bars of fewer than 2 beats (`MIN_METER`). With no bar of 2 or more beats, there is no usual count (0) and no meter.
- Half-time filling inserts no downbeats when there is no usual count.

### Sections in 5 or 7, from repetition

Per beat, the mean of the frame features over the beat (the same log-mel and chroma the phrase finder uses). Each feature column is z-scored over the track, and each beat's vector is scaled to unit length. Similarity at lag L is the dot product of beat i and beat i + L.

- **Windows:** 32 beats long, every 8 beats, plus one window ending at the last beat. In each window, the mean similarity at every lag from 2 to 14, over the pairs whose first beat is in the window. A window where some lag has fewer than 16 pairs is left out.
- **Period score** for P in 3, 4, 5, 6, 7: the mean of the similarities at P and 2P, minus the median over all lags 2–14. The window's period is the best P if it leads the second best by at least 0.10. Otherwise it has none.
- **Odd sections:** the beats covered by windows whose period is 5 or 7, in runs of the same period. A run is trimmed beat by beat from each end while the local lead is 0 or less. The local lead at beat i is the local similarity at P, minus the highest local similarity at any other period, as a moving average over P beats (centred, zero outside the track). The local similarity at L is the mean similarity of beat i with the beats at i ± L and i ± 2L that exist.
- A trimmed section of at least 6 bars (6 × P beats) is an odd section. The strips trimmed off its ends get no bars: a meter change is never placed exactly enough to trust a bar there.

Periods 3, 4 and 6 are never odd sections: the beat model handles those meters, and on real tracks period 3 shows up in songs it already gets right.

### Bars in odd sections

- Inside an odd section the beat model's downbeats are dropped.
- **Bar start:** the bar's first beat is decided only in a section of at least 16 bars. Per beat, take the highest downbeat activation within 2 frames (the same window as the activation rule), then average it per phase (beat index in the section mod P).
  - Take the best phase and the second best. If they are within 0.05 of each other, they're a tie. Of the two, pick the one that starts the longer group: phase a over b when (b − a) mod P is larger than (a − b) mod P.
  - The pick must lead every phase other than the tied pair by at least 0.05. Otherwise there's no bar start.
- With a bar start, the section gets a bar every P beats from it, through the section's last beat. These downbeats skip the activation rule, like filled half-time downbeats.
- Without one, the section gets a single bar start, never confident, at its first beat. The whole section then shows as skipped.

### Everything else as before, per meter

- Half-time filling, the usual count and the meter work on the bars outside odd sections.
- Each bar is checked against its own expected beat count: P in an odd section, the usual count elsewhere. The length rule compares a bar only with neighbouring bars of the same expected count.
- `meter` in the analysis is the expected beat count shared by the most confident bars (a tie goes to the smaller count), or none without confident bars. On a track without odd sections that's the usual count, as before, whenever any bar is confident.
- The analysis gets `odd_meter_sections`: a list of `{"start", "end", "beats"}`, from the section's first beat to its last beat, in seconds. `ANALYSIS_VERSION` goes up.
- The marker note says `meter 4 (7 in places)` when there are odd sections, listing each odd period once, ascending.

Phrases need no change: they work on stretches of confident bars of any length.

### Checks

- A synthetic fixture has the quality behind the problem: a one-bar bass riff, one note per beat, repeating over a held chord, in 7 or 5 beats a bar. It reproduces the failure on the current code (no meter, inserted downbeats), and the same riff in 4/4 keeps all its bars.
- A mixed song (7, then 4, then 7) gets no wrong bars, and its 4/4 middle keeps its bars.
- The real tracks are checked locally: the 32 tracks without odd sections give exactly the same bars, and the odd-meter track gets bars in its long 7-beat section and its 4/4 section. Their results stay out of the repo.

Thresholds (0.10 period lead, 6 and 16 bars, 0.05 tie and phase lead, "longer group first") were set on the synthetic fixtures and one real odd-meter track. They go in `docs/issues/thresholds-tuned-on-synthetic-audio.md`.
