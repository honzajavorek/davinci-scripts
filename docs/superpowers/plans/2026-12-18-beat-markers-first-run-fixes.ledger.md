# SDD ledger — plan: docs/superpowers/plans/2026-12-18-beat-markers-first-run-fixes.md
Mode: local, on main. Agents: implementer/reviewer/final-reviewer.
Preflight: T1 stem (no frames) ↔ T2 M.stem ok; T1 ROOT ↔ T2 ROOT_SUFFIX ↔ T3 install ok; T4 docs after T1–3 ok. Clean.
Task 1: review round 1 → 2 Important (`;` treated as DF at any rate; osascript without timeout) + poison path gives no notification + minors (CSV read twice, note-format coupling comment, clip_rate/clip_fps duplication). All sent in fix round 1.
Task 1: fix round 1/5 (6 addressed, 0 open; commits 22a05db..9167bfa)
Task 1: complete (commits 50a3f9e..9167bfa, review clean after 1 fix round)
Task 2: complete (commits 9167bfa..328473b, review clean). Minor (deferred): sorted_frames alias; failures before the helper is reached are silent (print only) — known limitation of the free Resolve; check lua fixture is per-test.
Task 3: complete (commits 328473b..a642851, review clean). Minor (deferred): .DS_Store would block trashing the old folder (checked: the real old folder has none today); symlinked old folder; type hint of old_folder_notes; folder named Beat Markers.lua accepted.
Task 4: review round 1 → 1 Important (README doesn't name Script Editor as the notifying app) + minors (spec Design section stale; no feedback when nothing selected / helper down; dropped foreign-marker report). All sent in fix round 1.
Task 4: fix round 1/5 (4 addressed, 0 open; commits 5e8a624..a98e0e6)
Task 4: complete (commits a642851..a98e0e6, review clean after 1 fix round)
Final review: 2 Important (plan status — controller does at finish; silent failures before the helper — file issue + README line) + minors 3–5, 8 sent in one fix wave. 7 (counts from note text) and 9 (Request rate representation) included as cheap cleanups.
Final review: fix wave done (a98e0e6..ee62fb7), re-review clean, 262 tests pass.
Ruling: two residual serve loops (dangling-symlink request; results/ removed mid-run) parked, not filed — both need a hand-made broken folder — cost if wrong: helper spins until killed.
