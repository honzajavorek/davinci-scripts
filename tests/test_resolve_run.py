import subprocess
import sys
from pathlib import Path

from fake_resolve import (
    FakeMediaPool,
    FakeMediaPoolItem,
    FakeProject,
    FakeResolve,
    FakeTimeline,
    FakeTimelineItem,
)

from davinci_scripts.resolve import run
from davinci_scripts.resolve.markers import TAG, Marker
from davinci_scripts.resolve.run import (
    AnalysisFailed,
    ApplyReport,
    apply_markers,
    main,
)

REPO = Path("/repo")
NO_SELECTION = "Select clips in the Media Pool or on the timeline first."


def level(name, times, confidence=1.0, skipped=()):
    return {
        "level": name,
        "times": list(times),
        "skipped": [{"start": start, "end": end} for start, end in skipped],
        "confidence": confidence,
    }


def analysis(*levels):
    return {"version": 1, "duration": 100.0, "meter": 4, "levels": list(levels)}


def beat_marker(frame):
    return Marker(frame, "Cream", "Beat", "beat, confidence 1.00", "beat")


def bar_marker(frame, name="Bar 1"):
    return Marker(frame, "Sky", name, "bar, confidence 1.00", "bar")


def stored(marker):
    """The marker as Resolve keeps it after the script added it"""
    return {
        "color": marker.color,
        "name": marker.name,
        "note": marker.note,
        "duration": 1,
        "customData": TAG,
    }


def foreign_marker():
    return {
        "color": "Blue",
        "name": "Mine",
        "note": "a marker of my own",
        "duration": 1,
        "customData": "",
    }


def make_resolve(page="edit", timeline_clips=None, pool_clips=()):
    timeline = None
    if timeline_clips is not None:
        timeline = FakeTimeline([FakeTimelineItem(clip) for clip in timeline_clips])
    project = FakeProject(FakeMediaPool(list(pool_clips)), timeline)
    return FakeResolve(page, project)


def test_apply_replaces_only_own_markers():
    foreign = foreign_marker()
    item = FakeMediaPoolItem("clip", markers={5: stored(beat_marker(5)), 20: foreign})

    report = apply_markers(item, [beat_marker(7), bar_marker(8)])
    assert report == ApplyReport(
        added={"beat": 1, "bar": 1}, skipped_foreign=0, removed=1
    )
    assert item.markers == {
        7: stored(beat_marker(7)),
        8: stored(bar_marker(8)),
        20: foreign,
    }

    report = apply_markers(item, [])
    assert report == ApplyReport(added={}, skipped_foreign=0, removed=2)
    assert item.markers == {20: foreign}


def test_apply_keeps_foreign_marker_on_same_frame():
    foreign = foreign_marker()
    item = FakeMediaPoolItem("clip", markers={50: foreign})

    report = apply_markers(item, [beat_marker(50), beat_marker(51)])

    assert report == ApplyReport(added={"beat": 1}, skipped_foreign=1, removed=0)
    assert item.markers == {50: foreign, 51: stored(beat_marker(51))}


def test_run_skips_clip_without_file_path(monkeypatch):
    clip = FakeMediaPoolItem("Generator", file_path="")
    calls = []
    monkeypatch.setattr(run, "analyse", lambda path, repo: calls.append(path))
    logs = []

    main(make_resolve(pool_clips=[clip]), REPO, log=logs.append)

    assert logs == [
        "Generator: skipped, it has no file (a generator or compound clip)."
    ]
    assert calls == []
    assert clip.markers == {}


def test_run_continues_after_failing_clip(monkeypatch):
    first = FakeMediaPoolItem("First", file_path="/media/first.wav")
    second = FakeMediaPoolItem("Second", file_path="/media/second.wav", fps="25")
    second_analysis = analysis(
        level("beat", [1.0, 2.0]),
        level("bar", [1.0], 0.5, skipped=[(5.0, 9.5)]),
        level("half-phrase", []),
        level("phrase", []),
    )

    def fake_analyse(path, repo):
        if path.endswith("first.wav"):
            raise AnalysisFailed("no audio stream")
        return second_analysis

    monkeypatch.setattr(run, "analyse", fake_analyse)
    logs = []

    main(make_resolve(pool_clips=[first, second]), REPO, log=logs.append)

    assert logs == [
        "First: failed: no audio stream",
        "Second: beat 1, bar 1; meter 4; skipped 0:05–0:09; 0 foreign markers skipped",
    ]
    assert second.markers == {
        25: {**stored(bar_marker(25)), "note": "bar, confidence 0.50"},
        50: stored(beat_marker(50)),
    }


def test_run_nothing_selected(monkeypatch):
    def fail_if_called(path, repo):
        raise AssertionError("analyse must not run without a selection")

    monkeypatch.setattr(run, "analyse", fail_if_called)
    logs = []

    main(make_resolve(), REPO, log=logs.append)

    assert logs == [NO_SELECTION]


def test_resolve_package_is_stdlib_only():
    src = Path(__file__).resolve().parents[1] / "src"
    code = (
        f"import sys; sys.path.insert(0, {str(src)!r}); "
        "import davinci_scripts.resolve.run; "
        "banned = {'numpy', 'torch', 'click', 'beat_this'}; "
        "assert not banned & set(sys.modules), banned & set(sys.modules)"
    )
    subprocess.run([sys.executable, "-I", "-c", code], check=True)
