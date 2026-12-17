# Notes for coding agents

davinci-scripts: scripts for DaVinci Resolve (free), run from its *Workspace → Scripts* menu, on one Mac. Design: `docs/superpowers/specs/`, plans: `docs/superpowers/plans/`.

## Definition of done

On top of the usual (tests, linters, review): `README.md` is updated whenever a change affects what a script does or how to use it. The README is user documentation for a human: brief and to the point. Reading it, one should know exactly what each script does and how to install and use it. No implementation details.

## Bugs found on real tracks

When a script gets something wrong on a real track, fix it test-first, without the real track:

1. Generate synthetic audio that has the same musical quality behind the problem.
2. Run it through the current code and confirm it reproduces the problem: it fails the same way the real track did (not a false negative), and the failure comes from that quality, not from something else in the sample (not a false positive, e.g. check that a variant without that quality passes).
3. Add the generator as a test fixture and write a failing test on it.
4. Then fix the implementation, and confirm the real track locally.

## Confidentiality

This repo is public, but the projects and music it's used on are confidential. Never name or identify the real material: no song or artist titles, file names, project names, paths, lyrics, durations or tempos that could point to a specific track, and no audio taken from it. This applies everywhere that leaves the machine or lands in git: test fixtures, test names, code comments, docs, specs, plans, issues, commit messages and PR text.

- Test with synthetic audio generated in the tests, or with freely licensed samples that are clearly unrelated.
- When describing what a real track showed, use vague terms for its qualities ("a pop song with a pickup bar", "an electronic track with 8-bar phrases") and name nothing.
- Analysing real tracks locally is fine. Their results stay out of the repo.
