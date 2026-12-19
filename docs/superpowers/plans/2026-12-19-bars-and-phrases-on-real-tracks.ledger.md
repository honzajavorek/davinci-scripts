# SDD ledger — plan: docs/superpowers/plans/2026-12-19-bars-and-phrases-on-real-tracks.md
Ruling: no preflight subagent; controller prototyped on real tracks — cost if wrong: a spec gap shows in review
Ruling: commits cannot be signed overnight (1Password locked, Honza asleep) and unsigned commits are not allowed: work stays uncommitted. After each task the controller saves its diff as patch-N-*.patch here and stages the task paths; in the morning commit patch by patch (git reset; git apply --cached patch-N; commit) — cost if wrong: patches must be re-applied by hand
Base HEAD: 7a16972
Task 1: complete (patch-1-no-beat-markers.patch, staged; review clean apart from minors, fixed in round 1)
Ruling: round-1 re-review done by controller reading the fix diff (3 minor, mechanical edits; 279 tests pass) — cost if wrong: a Lua-test slip, caught by the final review
Note for Honza: old Lua in Resolve keeps working with the new helper; re-dragging the script is optional
Task 2: review round 1 → 2 Important (last bar not counted like confident_bars; insertion wiring untested end to end) + minors (raw beat level; mask instead of float matching). Sent to implementer. Real-track check of the implementation: bar coverage up on many tracks, down on none.
Task 2: fix round 1 (4 addressed, 0 open)
Task 2: complete (patch-2-half-time.patch, staged; review clean after 1 fix round). Real tracks: bar coverage up on many, down on none
Task 3: implemented; controller real-track check: phrases on most real tracks (few before), bar coverage unchanged
Task 3: review round 1 → 2 Important (seed choice; ±1 bar risk undocumented) + minors (spec: z-scored features; MIN_VARIATION comment; identical-bars test; README check). Ruling: no ±1 correction now — no ground truth; Honza checks placement by ear — cost if wrong: phrase marks one bar off on some tracks
Task 3: fix round 1 (all addressed; controller checked the docs/seed diff) — complete (patch-3-phrases.patch, staged)
Task 4: real-track check on final code — phrases on most tracks, no bar regressions (numbers stay local)
Final review: 2 Important (plan status — controller; half-time test can pass vacuously) + minors 3 (ledger wording — fixed by controller), 4; leave-it-better 5, 6 — all sent in one fix wave
Final review: fix wave done, re-review clean (all addressed). 309 tests pass.
Morning commit plan (signing needs 1Password): git reset; then for N in 0..4: git apply --cached patch-N-*.patch && git commit -m <msg>; messages: 0 "Spec and plan: bars and phrases on real tracks", 1 "No beat markers: bars, half-phrases and phrases only", 2 "Fill half-time sections so the bar grid runs through", 3 "Phrases from the strongest changes, by peak voting", 4 "Final review fixes: one phrase confidence, phrase gaps shown once, plan done"; then copy this ledger to docs/superpowers/plans/2026-12-19-bars-and-phrases-on-real-tracks.ledger.md, commit, pull --rebase, push.
