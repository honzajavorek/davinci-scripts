# SDD ledger — plan: docs/superpowers/plans/2026-12-18-beat-markers-sandbox.md
Mode: local, on main (per workflow). Agents: implementer-cheap / implementer / reviewer / final-reviewer, no model param. Honza away; decisions delegated (spec says so).

Preflight:
| Pair / task | Produces → consumes | Found |
|---|---|---|
| T1→T3 | Request, parse_stem, media_path, plan_markers, parse_fps, analysis_note | ok |
| T2→T3 | marker_timeline(markers, summary, frames, rate), error_timeline(message, rate) | ok |
| T2→T5 | special names, summary at frame `frames`, error at 0 | ok |
| T3→T4 | serve.ROOT | ok |
| T4→T5 | placeholder `Beat Markers.lua` created in T4, replaced in T5 | ok |
| T1/T4 test_install.py | T1 drops resolve-dependent tests, T4 rewrites file | ok |
| T1 self | deletes resolve pkg + menu .py; only test_install/test_resolve_* depend on it (grep) | ok |
| T2..T6 self | tests vs code consistent | ok |
| T7 | Honza only, not dispatched | ok |
Task 1: review round 1 → 1 Important (run id pattern lowercase-hex instead of [0-9A-Za-z-]+). Per workflow, rejected cheap task goes to `implementer` (label note: cheap label fine, implementer narrowed a constraint the brief didn't carry — Global Constraints aren't in task briefs; include them in later dispatches).
Task 1: minor (deferred): no test for unknown clip fps like `24-DF` in stem; FPS table only half parametrized.
Task 1: note for Task 3: helper package has no stdlib-only/no-heavy-import guard (old test deleted) — not required by spec (serve imports analyser anyway).
Task 1: fix round 1/5 (2 addressed, 0 open; commits 5a1c32e..8e613bd)
Task 1: complete (commits 1b64edf..8e613bd, review clean after 1 fix round)
Task 2: review round 1 → spec ❌, 2 Important (OTIO objects miss keys of Resolve's verified export; no test pins the key set). Rejected cheap → `implementer`. Wrong label? No — brief said "copies the shape" but didn't list keys; plan defect (keys only in controller's context).
Task 2: minor (deferred → included in fix anyway): fractional-rate test checks only start; comment about uniform colour.
Task 2: fix round 1/5 (3 addressed, 0 open; commits e271057..069963f)
Task 2: complete (commits 8e613bd..069963f, review clean after 1 fix round)
Task 3: review round 1 → spec ✅, 1 Important (unexpected exception = poison request blocking the queue, script waits 10 min silently). Minors 2–4 (vanished file, dead fallback branch, stale .tmp) sent along with the fix.
Task 3: minor (deferred): test_cli_serve doesn't check use_cache=True; CacheError/OSError not tested separately; Request could carry parsed rates.
Task 3: fix round 1/5 (4 addressed, 0 open; commits a8a1e23..52353cf)
Task 3: complete (commits 069963f..52353cf, review clean after 1 fix round). Parked low: vanished request during read_bytes → stray ERROR result (rare).
Task 4: complete (commits 52353cf..2c04d0b, review clean). Minor (deferred): no test of failing bootstrap; install()-level test of old-link safety; open calls before summary; bootout/bootstrap race (retry if seen).
Ruling: Lua root from os.getenv("HOME") — no user name in repo — in the sandbox HOME is likely the container's Data dir, whose Movies is a symlink to ~/Movies, so paths should still resolve — cost if wrong: Task 7 shows timeouts; then hardcode via /Users/<name> derived from the container path.
Task 5: review round 1 → 3 Important (GetMarkers per frame in apply; unguarded timeline:GetSelectedClips; `#` emptiness check on possibly dict-like Resolve tables) + minors 4–9 (no-current-timeline test, pcall around delete/restore, env mutation, coverage gaps, float keys, ROOT cross-check) — all sent in fix round 1.
Task 5: fix round 1/5 (8 addressed, 1 partly open — restore skipped when delete fails; plus optional: method lookup outside pcall; commits 04a5e3e..a3df718)
Task 5: fix round 2/5 (3 addressed, 0 open; commits a3df718..06a45ee)
Task 5: complete (commits 2c04d0b..06a45ee, review clean after 2 fix rounds)
Task 6: complete (commits 06a45ee..94a85c4, review clean). Minor (deferred → final fix wave): README dropped what-to-select clause; no mention that install starts a background helper.
Final review: 1 Important (timeline rate in stem lacks -DF) + minors 2–8. One fix wave dispatched (all except the parked vanished-during-read stray ERROR result).
Ruling: stray ERROR result when a request vanishes mid-read is dropped, not filed — only two concurrent serve instances can cause it, and the extra result file is cleaned up after a day — cost if wrong: a harmless stale file.
Final review: fix wave done (94a85c4..1d7b22e, 6 commits), re-review clean. 208 tests pass, ruff clean.
