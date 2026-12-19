from pathlib import Path

import pytest
from analysis_builders import analysis, level
from lupa.lua51 import LuaError, LuaRuntime

from davinci_scripts.helper.markers import FPS_VALUES, plan_markers
from davinci_scripts.helper.requests import parse_stem

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "resolve" / "Utility" / "Beat Markers.lua"
FAKES = Path(__file__).parent / "fake_resolve.lua"


@pytest.fixture
def lua():
    runtime = LuaRuntime(unpack_returned_tuples=True)
    runtime.execute("BEAT_MARKERS_TEST = true")
    runtime.globals().F = runtime.execute(FAKES.read_text())
    runtime.globals().M = runtime.execute(SCRIPT.read_text())
    return runtime


def py(lua_table):
    return list(lua_table.values())


def test_pick_clips_timeline_on_edit_page_pool_elsewhere(lua):
    result = lua.execute("""
        local a, b = F.clip("a.wav"), F.clip("b.wav")
        local items, pool = {F.item(a)}, {b}
        return M.pick_clips("edit", items, pool)[1]:GetName(),
               M.pick_clips("cut", items, pool)[1]:GetName(),
               M.pick_clips("media", items, pool)[1]:GetName(),
               M.pick_clips("edit", {}, pool)[1]:GetName()
    """)
    assert result == ("a.wav", "a.wav", "b.wav", "b.wav")


def test_pick_clips_drops_duplicates_and_nil(lua):
    count = lua.execute("""
        local a = F.clip("a.wav")
        local items = {F.item(a), F.item(a), F.item(nil), F.item(F.clip("b.wav"))}
        return #M.pick_clips("edit", items, {})
    """)
    assert count == 2


def test_stem(lua):
    assert lua.eval('M.stem("ab", 2, "29.97 DF", "24")') == "ab__2__29.97-DF__24"


def test_color_for_names(lua):
    colors = lua.eval(
        '{M.color_for("Bar 3"), M.color_for("4 bars"), M.color_for("Phrase 2")}'
    )
    assert py(colors) == ["Sky", "Yellow", "Red"]
    with pytest.raises(LuaError, match="Unknown marker name"):
        lua.eval('M.color_for("Beat")')
    with pytest.raises(LuaError):
        lua.eval('M.color_for("Other")')


def test_read_result_splits_summary_and_error(lua):
    out = lua.execute("""
        local r = M.read_result({
            [10] = {name = "Bar 1", note = "n1"},
            [5] = {name = "davinci-scripts:summary", note = "meter 4"},
            [7] = {name = "davinci-scripts:error", note = "boom"},
        })
        return #r.planned, r.planned[1].frame, r.planned[1].name, r.planned[1].note, r.summary, r.err
    """)
    assert out == (1, 10, "Bar 1", "n1", "meter 4", "boom")


def test_apply_replaces_own_markers(lua):
    out = lua.execute("""
        local clip = F.clip("a.wav", {markers = {
            [3] = {name = "Beat", color = "Cream", customData = "davinci-scripts:beats"},
        }})
        local added, skipped = M.apply(clip, {
            {frame = 0, name = "Phrase 1", note = "x"},
            {frame = 3, name = "Bar 1", note = "y"},
            {frame = 6, name = "Bar 2", note = "z"},
            {frame = 9, name = "Bar 3", note = "w"},
        })
        local m = clip:GetMarkers()
        return added.bar, added.phrase, added["half-phrase"], skipped,
               m[0].color, m[6].color, m[9].customData, m[3].note, m[0].duration
    """)
    assert out == (3, 1, None, 0, "Red", "Sky", "davinci-scripts:beats", "y", 1)


def test_apply_deletes_beat_markers_from_earlier_runs(lua):
    out = lua.execute("""
        local clip = F.clip("a.wav", {markers = {
            [7] = {name = "Beat", color = "Cream", customData = "davinci-scripts:beats"},
        }})
        local added, skipped = M.apply(clip, {})
        return F.count(clip:GetMarkers()), added.bar, skipped
    """)
    assert out == (0, None, 0)


def test_apply_keeps_foreign_marker(lua):
    out = lua.execute("""
        local clip = F.clip("a.wav", {markers = {[25] = {name = "Mine", color = "Blue", customData = ""}}})
        local added, skipped = M.apply(clip, {{frame = 25, name = "Bar 1", note = "x"}, {frame = 26, name = "Bar 1", note = "x"}})
        return skipped, clip:GetMarkers()[25].name, added.bar
    """)
    assert out == (1, "Mine", 1)


def test_apply_raises_when_add_fails(lua):
    with pytest.raises(LuaError):
        lua.execute(
            """M.apply(F.clip("a.wav", {fail_add = true}), {{frame = 1, name = "Bar 1", note = ""}})"""
        )


def test_summary_line(lua):
    line = lua.eval(
        'M.summary_line("clip.wav", {bar = 30, phrase = 4}, "meter 4; skipped none", 1)'
    )
    assert (
        line
        == "clip.wav: bar 30, phrase 4; meter 4; skipped none; 1 foreign marker skipped"
    )


def test_run_nothing_selected(lua):
    lines = lua.execute("""
        local w = F.world("media")
        return M.run(w.resolve, w.env())
    """)
    assert py(lines) == ["Select clips in the Media Pool or on the timeline first."]


RESULT = """{
    [0] = {name = "Phrase 1", note = "phrase"},
    [10] = {name = "Bar 1", note = "bar"},
    [20] = {name = "Bar 2", note = "bar"},
    [99] = {name = "davinci-scripts:summary", note = "meter 4; skipped none"},
}"""


def test_run_marks_clip_end_to_end(lua):
    out = lua.execute(f"""
        local w = F.world("media")
        local clip = F.clip("clip.wav", {{fps = "29.97 DF"}})
        w.pool.selected = {{clip}}
        local original = F.timeline("mine")
        w.project.current = original
        local lines = M.run(w.resolve, w.env(function(world, stem) world.answer(stem, {RESULT}) end))
        return lines[1], #lines, w.exports[1].path, w.imports[1].path, w.imports[1].name,
               clip:GetMarkers()[20].name, #w.deleted, w.project.current == original
    """)
    stem = "run1__1__29.97-DF__24"
    assert out == (
        "clip.wav: bar 2, phrase 1; meter 4; skipped none",
        1,
        f"/r/requests/{stem}.csv",
        f"/r/results/{stem}.otio",
        f"davinci-scripts {stem}",
        "Bar 2",
        1,
        True,
    )


def test_run_skips_clip_without_file(lua):
    lines = lua.execute("""
        local w = F.world("media")
        w.pool.selected = {F.clip("clip.wav", {path = ""})}
        return M.run(w.resolve, w.env())
    """)
    assert py(lines) == ["clip.wav: skipped, it has no file"]


def test_timeout_reports_helper_and_changes_nothing(lua):
    out = lua.execute("""
        local w = F.world("media")
        local clip = F.clip("clip.wav")
        w.pool.selected = {clip}
        local lines = M.run(w.resolve, w.env())
        return lines[1], #lines, #w.imports, F.count(clip:GetMarkers()) == 0
    """)
    assert out[0].startswith("The helper didn't answer within 10 minutes.")
    assert "uv run davinci-scripts install" in out[0]
    assert out[1:] == (1, 0, True)


def test_error_result_is_reported_and_other_clips_marked(lua):
    out = lua.execute("""
        local w = F.world("media")
        local bad, good = F.clip("bad.wav"), F.clip("good.wav")
        w.pool.selected = {bad, good}
        local lines = M.run(w.resolve, w.env(function(world, stem)
            if string.find(stem, "^run1__1__") then
                world.answer(stem, {[0] = {name = "davinci-scripts:error", note = "no audio"}})
            else
                world.answer(stem, {[4] = {name = "Bar 1", note = "b"}})
            end
        end))
        return lines[1], lines[2], F.count(bad:GetMarkers()) == 0, good:GetMarkers()[4].name
    """)
    assert out == ("bad.wav: no audio", "good.wav: bar 1", True, "Bar 1")


def test_temp_timeline_deleted_and_current_restored_when_add_fails(lua):
    out = lua.execute(f"""
        local w = F.world("media")
        w.pool.selected = {{F.clip("clip.wav", {{fail_add = true}})}}
        local original = F.timeline("mine")
        w.project.current = original
        local lines = M.run(w.resolve, w.env(function(world, stem) world.answer(stem, {RESULT}) end))
        return lines[1], #w.deleted, w.project.current == original
    """)
    assert out[0].startswith("clip.wav: ")
    assert out[1:] == (1, True)


def test_pick_clips_handles_dict_like_resolve_tables(lua):
    out = lua.execute("""
        local a, b = F.clip("a.wav"), F.clip("b.wav")
        local items = {[3] = F.item(a), [7] = F.item(b)}
        local from_items = M.pick_clips("edit", items, {})
        local from_pool = M.pick_clips("media", {}, {[2] = a, [5] = b})
        return #from_items, from_items[1]:GetName(), from_items[2]:GetName(), #from_pool, from_pool[2]:GetName()
    """)
    assert out == (2, "a.wav", "b.wav", 2, "b.wav")


def test_apply_reads_markers_once(lua):
    calls = lua.execute("""
        local clip = F.clip("a.wav", {markers = {[8] = {name = "x", customData = ""}, [9] = {name = "y", customData = ""}}})
        local n = 0
        local get = clip.GetMarkers
        clip.GetMarkers = function(self) n = n + 1; return get(self) end
        M.apply(clip, {{frame = 1, name = "Bar 1", note = ""}, {frame = 2, name = "Bar 1", note = ""}})
        return n
    """)
    assert calls == 1


def test_apply_with_float_frame_keys(lua):
    out = lua.execute("""
        local clip = F.clip("a.wav", {markers = {[3.0] = {name = "Beat", customData = "davinci-scripts:beats"}}})
        local added = M.apply(clip, {{frame = 3.0, name = "Bar 1", note = ""}})
        return added.bar, clip:GetMarkers()[3].name
    """)
    assert out == (1, "Bar 1")


def test_run_survives_timeline_without_get_selected_clips(lua):
    out = lua.execute("""
        local w = F.world("edit")
        w.pool.selected = {F.clip("clip.wav")}
        w.project.current = {GetName = function() return "mine" end}
        local lines = M.run(w.resolve, w.env(function(world, stem) world.answer(stem, {[2] = {name = "Bar 1", note = ""}}) end))
        return lines[1]
    """)
    assert out == "clip.wav: bar 1"


def test_run_survives_failing_get_selected_clips(lua):
    out = lua.execute("""
        local w = F.world("cut")
        w.pool.selected = {F.clip("clip.wav")}
        w.project.current = {GetSelectedClips = function() error("nope") end}
        return M.run(w.resolve, w.env(function(world, stem) world.answer(stem, {[2] = {name = "Bar 1", note = ""}}) end))[1]
    """)
    assert out == "clip.wav: bar 1"


def test_run_without_current_timeline_never_restores_nil(lua):
    out = lua.execute("""
        local w = F.world("media")
        w.pool.selected = {F.clip("clip.wav")}
        local lines = M.run(w.resolve, w.env(function(world, stem) world.answer(stem, {[2] = {name = "Bar 1", note = ""}}) end))
        return lines[1], w.project.set_calls
    """)
    assert out == ("clip.wav: bar 1", 0)


def test_cleanup_failures_become_notes_and_other_clips_continue(lua):
    out = lua.execute("""
        local w = F.world("media")
        local a, b = F.clip("a.wav"), F.clip("b.wav")
        w.pool.selected = {a, b}
        w.project.current = F.timeline("mine")
        w.pool.DeleteTimelines = function() error("cannot delete") end
        local lines = M.run(w.resolve, w.env(function(world, stem) world.answer(stem, {[2] = {name = "Bar 1", note = ""}}) end))
        return #lines, lines[1], lines[2], b:GetMarkers()[2].name
    """)
    assert out[0] == 2
    assert out[1].startswith("a.wav: bar 1") and "cannot delete" in out[1]
    assert out[2].startswith("b.wav: bar 1")
    assert out[3] == "Bar 1"


def test_import_returning_nil_is_reported(lua):
    lines = lua.execute("""
        local w = F.world("media")
        w.pool.selected = {F.clip("clip.wav")}
        local env = w.env()
        w.pool.ImportTimelineFromFile = function() return nil end
        w.fs[w.root .. "results/run1__1__25__24.otio"] = true
        return M.run(w.resolve, env)
    """)
    assert py(lines) == ["clip.wav: Resolve could not import the result"]


def test_export_failure_is_reported(lua):
    lines = lua.execute("""
        local w = F.world("media")
        w.pool.selected = {F.clip("clip.wav")}
        w.pool.ExportMetadata = function() return false end
        return M.run(w.resolve, w.env())
    """)
    assert py(lines) == ["clip.wav: Resolve could not write the request"]


def test_partial_timeout_imports_nothing(lua):
    out = lua.execute("""
        local w = F.world("media")
        local a, b = F.clip("a.wav"), F.clip("b.wav")
        w.pool.selected = {a, b}
        w.answer("run1__1__25__24", {[2] = {name = "Bar 1", note = ""}})
        local lines = M.run(w.resolve, w.env())
        return #lines, #w.imports, F.count(a:GetMarkers()) == 0
    """)
    assert out == (1, 0, True)


def test_foreign_count_reaches_summary_line(lua):
    line = lua.execute("""
        local w = F.world("media")
        w.pool.selected = {F.clip("clip.wav", {markers = {[2] = {name = "Mine", customData = ""}}})}
        return M.run(w.resolve, w.env(function(world, stem)
            world.answer(stem, {[2] = {name = "Bar 1", note = ""}, [4] = {name = "Bar 1", note = ""}})
        end))[1]
    """)
    assert line == "clip.wav: bar 1; 1 foreign marker skipped"


def test_root_matches_helper_root(lua):
    from davinci_scripts.helper.serve import ROOT

    suffix = lua.eval("M.ROOT_SUFFIX")
    assert str(Path.home()) + suffix == str(ROOT) + "/"


def test_failing_delete_still_restores_the_timeline(lua):
    out = lua.execute("""
        local w = F.world("media")
        w.pool.selected = {F.clip("clip.wav")}
        local original = F.timeline("mine")
        w.project.current = original
        w.pool.DeleteTimelines = function() error("cannot delete") end
        local lines = M.run(w.resolve, w.env(function(world, stem) world.answer(stem, {[2] = {name = "Bar 1", note = ""}}) end))
        return lines[1], w.project.current == original
    """)
    assert "cannot delete" in out[0]
    assert out[1] is True


def test_unknown_index_on_timeline_userdata_is_survived(lua):
    out = lua.execute("""
        local w = F.world("edit")
        w.pool.selected = {F.clip("clip.wav")}
        w.project.current = setmetatable({}, {__index = function() error("no such member") end})
        return M.run(w.resolve, w.env(function(world, stem) world.answer(stem, {[2] = {name = "Bar 1", note = ""}}) end))[1]
    """)
    assert out == "clip.wav: bar 1"


@pytest.mark.parametrize("name", sorted(FPS_VALUES))
def test_stem_parses_in_python_for_every_rate(lua, name):
    stem = lua.eval(f'M.stem("ab", 2, "{name}", "{name}")')
    request = parse_stem(stem)
    assert request.clip_rate == FPS_VALUES[name]
    assert request.timeline_rate == FPS_VALUES[name]


def test_color_for_accepts_every_planned_marker_name(lua):
    result = analysis(
        level("beat", [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0]),
        level("bar", [0.0, 2.0]),
        level("half-phrase", [1.0]),
        level("phrase", [3.0]),
    )
    markers = plan_markers(result, 24.0, 1000)
    assert {marker.level for marker in markers} == {
        "bar",
        "half-phrase",
        "phrase",
    }
    color_for = lua.eval("M.color_for")
    for marker in markers:
        assert color_for(marker.name) == marker.color


def test_resolve_tables_with_flags_are_read_as_lists(lua):
    out = lua.execute("""
        local a, b = F.clip("a.wav"), F.clip("b.wav", {markers = {
            [4] = {name = "Mine", customData = ""},
            [5] = {name = "Beat", customData = "davinci-scripts:beats"},
        }})
        local pool = F.flagged({a, b})
        local items = F.flagged({F.item(a), F.item(b)})
        local clips = M.pick_clips("media", F.flagged({}), pool)
        local from_items = M.pick_clips("edit", items, {})
        local empty = M.pick_clips("edit", F.flagged({}), F.flagged({}))
        local result = M.read_result(F.flagged({[3] = {name = "Bar 1", note = "n"}}))
        local added = M.apply(b, {{frame = 3, name = "Bar 1", note = ""}})
        return #clips, clips[2]:GetName(), #from_items, #empty, #result.planned,
               added.bar, b:GetMarkers()[4].name, b:GetMarkers()[5]
    """)
    assert out == (2, "b.wav", 2, 0, 1, 1, "Mine", None)


def test_run_with_flagged_selection_end_to_end(lua):
    line = lua.execute("""
        local w = F.world("edit")
        w.pool.selected = {F.clip("clip.wav")}
        w.project.current = F.timeline("mine")
        return M.run(w.resolve, w.env(function(world, stem)
            world.answer(stem, {[2] = {name = "Bar 1", note = ""}})
        end))[1]
    """)
    assert line == "clip.wav: bar 1"


def test_main_opens_no_window_and_prints_lines(lua):
    out = lua.execute("""
        local printed = {}
        print = function(line) table.insert(printed, line) end
        local w = F.world("media")
        local touched = false
        fu = setmetatable({}, {__index = function() touched = true end})
        bmd = setmetatable({
            fileexists = function() return false end,
            wait = function() end,
            createuuid = function() return "run1" end,
        }, {__index = function() touched = true end})
        resolve = w.resolve
        os = {getenv = function() return "/home" end}
        M.main()
        return printed[1], touched
    """)
    assert out == ("Select clips in the Media Pool or on the timeline first.", False)
