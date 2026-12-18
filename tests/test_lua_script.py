from pathlib import Path

import pytest
from lupa.lua51 import LuaError, LuaRuntime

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
    assert (
        lua.eval('M.stem("ab", 2, "29.97 DF", "2352", "24")')
        == "ab__2__29.97-DF__2352__24"
    )


def test_color_for_names(lua):
    colors = lua.eval(
        '{M.color_for("Beat"), M.color_for("Bar 3"), M.color_for("4 bars"), M.color_for("Phrase 2")}'
    )
    assert py(colors) == ["Cream", "Sky", "Yellow", "Red"]
    with pytest.raises(LuaError):
        lua.eval('M.color_for("Other")')


def test_read_result_splits_summary_and_error(lua):
    out = lua.execute("""
        local r = M.read_result({
            [10] = {name = "Beat", note = "n1"},
            [5] = {name = "davinci-scripts:summary", note = "meter 4"},
            [7] = {name = "davinci-scripts:error", note = "boom"},
        })
        return #r.planned, r.planned[1].frame, r.planned[1].name, r.planned[1].note, r.summary, r.err
    """)
    assert out == (1, 10, "Beat", "n1", "meter 4", "boom")


def test_apply_replaces_own_markers(lua):
    out = lua.execute("""
        local clip = F.clip("a.wav", {markers = {
            [3] = {name = "Beat", color = "Cream", customData = "davinci-scripts:beats"},
        }})
        local added, skipped = M.apply(clip, {
            {frame = 0, name = "Phrase 1", note = "x"},
            {frame = 3, name = "Beat", note = "y"},
            {frame = 6, name = "Bar 2", note = "z"},
            {frame = 9, name = "Beat", note = "w"},
        })
        local m = clip:GetMarkers()
        return added.beat, added.bar, added.phrase, added["half-phrase"], skipped,
               m[0].color, m[6].color, m[9].customData, m[3].note, m[0].duration
    """)
    assert out == (2, 1, 1, None, 0, "Red", "Sky", "davinci-scripts:beats", "y", 1)


def test_apply_keeps_foreign_marker(lua):
    out = lua.execute("""
        local clip = F.clip("a.wav", {markers = {[25] = {name = "Mine", color = "Blue", customData = ""}}})
        local added, skipped = M.apply(clip, {{frame = 25, name = "Beat", note = "x"}, {frame = 26, name = "Beat", note = "x"}})
        return skipped, clip:GetMarkers()[25].name, added.beat
    """)
    assert out == (1, "Mine", 1)


def test_apply_raises_when_add_fails(lua):
    with pytest.raises(LuaError):
        lua.execute(
            """M.apply(F.clip("a.wav", {fail_add = true}), {{frame = 1, name = "Beat", note = ""}})"""
        )


def test_summary_line(lua):
    line = lua.eval(
        'M.summary_line("clip.wav", {beat = 120, bar = 30, phrase = 4}, "meter 4; skipped none", 1)'
    )
    assert (
        line
        == "clip.wav: beat 120, bar 30, phrase 4; meter 4; skipped none; 1 foreign marker skipped"
    )


def test_run_nothing_selected(lua):
    lines = lua.execute("""
        local w = F.world("media")
        return M.run(w.resolve, w.env())
    """)
    assert py(lines) == ["Select clips in the Media Pool or on the timeline first."]


RESULT = """{
    [0] = {name = "Phrase 1", note = "phrase"},
    [10] = {name = "Beat", note = "beat"},
    [20] = {name = "Bar 2", note = "bar"},
    [99] = {name = "davinci-scripts:summary", note = "meter 4; skipped none"},
}"""


def test_run_marks_clip_end_to_end(lua):
    out = lua.execute(f"""
        local w = F.world("media")
        local clip = F.clip("clip.wav", {{fps = "29.97 DF", frames = "2352"}})
        w.pool.selected = {{clip}}
        local original = F.timeline("mine")
        w.project.current = original
        local lines = M.run(w.resolve, w.env(function(world, stem) world.answer(stem, {RESULT}) end))
        return lines[1], #lines, w.exports[1].path, w.imports[1].path, w.imports[1].name,
               clip:GetMarkers()[20].name, #w.deleted, w.project.current == original
    """)
    stem = "run1__1__29.97-DF__2352__24"
    assert out == (
        "clip.wav: beat 1, bar 1, phrase 1; meter 4; skipped none",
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
        return lines[1], #lines, #w.imports, next(clip:GetMarkers()) == nil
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
                world.answer(stem, {[4] = {name = "Beat", note = "b"}})
            end
        end))
        return lines[1], lines[2], next(bad:GetMarkers()) == nil, good:GetMarkers()[4].name
    """)
    assert out == ("bad.wav: no audio", "good.wav: beat 1", True, "Beat")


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
