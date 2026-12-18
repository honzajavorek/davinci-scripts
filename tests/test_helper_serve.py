import json
import os

import pytest
from analysis_builders import analysis, level

from davinci_scripts.beats.audio import AudioError
from davinci_scripts.beats.cache import CacheError
from davinci_scripts.helper.otio import ERROR, SUMMARY
from davinci_scripts.helper.serve import serve

STEM = "run1__1__24__100__24"
CSV = "File Name,Clip Directory\r\nsong.wav,/media\r\n".encode("utf-16")


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now
        self.sleeps = 0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps += 1
        self.now += seconds


def fake_analysis(path):
    return analysis(level("beat", [0.0, 0.5, 1.0]), level("bar", [0.0]))


def write_request(root, stem=STEM, mtime=None):
    requests = root / "requests"
    requests.mkdir(parents=True, exist_ok=True)
    path = requests / f"{stem}.csv"
    path.write_bytes(CSV)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def run(root, analyse=fake_analysis, clock=None, **kwargs):
    clock = clock or Clock()
    handled = serve(root, analyse, clock=clock, sleep=clock.sleep, **kwargs)
    return handled, clock


def markers_of(path):
    timeline = json.loads(path.read_text())
    return timeline["tracks"]["markers"]


def test_serve_handles_request(tmp_path):
    clock = Clock()
    request = write_request(tmp_path, mtime=clock() - 10)
    handled, _ = run(tmp_path, clock=clock)
    assert handled == 1
    assert not request.exists()
    markers = markers_of(tmp_path / "results" / f"{STEM}.otio")
    names = [marker["name"] for marker in markers]
    assert "Bar 1" in names
    assert names.count("Beat") == 2
    assert names[-1] == SUMMARY


def test_serve_passes_media_path_to_analyse(tmp_path):
    clock = Clock()
    write_request(tmp_path, mtime=clock() - 10)
    seen = []

    def analyse(path):
        seen.append(str(path))
        return fake_analysis(path)

    run(tmp_path, analyse=analyse, clock=clock)
    assert seen == ["/media/song.wav"]


def test_serve_waits_for_settled_request(tmp_path):
    clock = Clock()
    write_request(tmp_path, mtime=clock())
    handled, clock = run(tmp_path, clock=clock, settle=1.0, poll=0.5)
    assert handled == 1
    assert clock.sleeps >= 2
    assert (tmp_path / "results" / f"{STEM}.otio").exists()


def test_serve_writes_error_timeline(tmp_path):
    clock = Clock()
    write_request(tmp_path, mtime=clock() - 10)

    def analyse(path):
        raise AudioError("no audio stream")

    run(tmp_path, analyse=analyse, clock=clock)
    markers = markers_of(tmp_path / "results" / f"{STEM}.otio")
    assert [marker["name"] for marker in markers] == [ERROR]
    assert markers[0]["metadata"]["Resolve_OTIO"]["Note"] == "no audio stream"


def test_serve_logs_one_line_per_request(tmp_path, capsys):
    clock = Clock()
    write_request(tmp_path, mtime=clock() - 10)
    bad = "run1__2__29.97-DF__100__59.94-DF"
    write_request(tmp_path, stem=bad, mtime=clock() - 10)

    calls = []

    def analyse(path):
        calls.append(path)
        if len(calls) > 1:
            raise AudioError("no audio stream")
        return fake_analysis(path)

    run(tmp_path, analyse=analyse, clock=clock)
    lines = capsys.readouterr().out.splitlines()
    assert lines == [f"{STEM}: result", f"{bad}: error"]


@pytest.mark.parametrize("error", [CacheError("corrupt cache"), OSError("disk full")])
def test_serve_cache_and_os_errors_give_error_results(tmp_path, error):
    clock = Clock()
    write_request(tmp_path, mtime=clock() - 10)

    def analyse(path):
        raise error

    run(tmp_path, analyse=analyse, clock=clock)
    markers = markers_of(tmp_path / "results" / f"{STEM}.otio")
    assert [marker["name"] for marker in markers] == [ERROR]
    assert markers[0]["metadata"]["Resolve_OTIO"]["Note"] == str(error)


def test_serve_bad_csv_gets_error_result(tmp_path):
    clock = Clock()
    path = write_request(tmp_path)
    path.write_bytes(b"not utf-16 \xff")
    os.utime(path, (clock() - 10, clock() - 10))
    run(tmp_path, clock=clock)
    markers = markers_of(tmp_path / "results" / f"{STEM}.otio")
    assert [marker["name"] for marker in markers] == [ERROR]


def test_serve_bad_stem_gets_error_result(tmp_path):
    clock = Clock()
    write_request(tmp_path, "garbage", mtime=clock() - 10)
    handled, _ = run(tmp_path, clock=clock)
    assert handled == 1
    markers = markers_of(tmp_path / "results" / "garbage.otio")
    assert [marker["name"] for marker in markers] == [ERROR]
    assert not (tmp_path / "requests" / "garbage.csv").exists()


def test_serve_deletes_old_results_only(tmp_path):
    clock = Clock()
    results = tmp_path / "results"
    results.mkdir()
    old = results / "old.otio"
    new = results / "new.otio"
    old.write_text("{}")
    new.write_text("{}")
    os.utime(old, (clock() - 100, clock() - 100))
    os.utime(new, (clock() - 5, clock() - 5))
    run(tmp_path, clock=clock, keep=50.0)
    assert not old.exists()
    assert new.exists()


def test_serve_never_leaves_tmp_files(tmp_path):
    clock = Clock()
    write_request(tmp_path, mtime=clock() - 10)
    run(tmp_path, clock=clock)
    assert list((tmp_path / "results").glob("*.tmp")) == []


def test_serve_with_no_requests_returns_zero(tmp_path):
    handled, _ = run(tmp_path)
    assert handled == 0
    assert (tmp_path / "requests").is_dir()
    assert (tmp_path / "results").is_dir()


def test_serve_unexpected_error_does_not_block_others(tmp_path, capsys):
    clock = Clock()
    write_request(tmp_path, "run1__1__24__100__24", mtime=clock() - 10)
    write_request(tmp_path, "run1__2__24__100__24", mtime=clock() - 10)

    def analyse(path):
        if not hasattr(analyse, "called"):
            analyse.called = True
            raise RuntimeError("boom")
        return fake_analysis(path)

    handled, _ = run(tmp_path, analyse=analyse, clock=clock)
    assert handled == 2
    assert list((tmp_path / "requests").glob("*.csv")) == []
    first = markers_of(tmp_path / "results" / "run1__1__24__100__24.otio")
    assert first[0]["name"] == ERROR
    assert "RuntimeError: boom" in first[0]["metadata"]["Resolve_OTIO"]["Note"]
    assert "Traceback" in capsys.readouterr().err
    second = markers_of(tmp_path / "results" / "run1__2__24__100__24.otio")
    assert second[-1]["name"] == SUMMARY


def test_serve_moves_request_aside_when_result_cannot_be_written(tmp_path, monkeypatch):
    from davinci_scripts.helper import serve as module

    clock = Clock()
    write_request(tmp_path, mtime=clock() - 10)

    def broken(*args):
        raise OSError("disk full")

    monkeypatch.setattr(module, "_write_result", broken)
    handled, _ = run(tmp_path, clock=clock)
    assert handled == 0
    assert (tmp_path / "requests" / "failed" / f"{STEM}.csv").exists()
    assert list((tmp_path / "requests").glob("*.csv")) == []


def test_serve_skips_request_that_vanishes(tmp_path, monkeypatch):
    clock = Clock()
    write_request(tmp_path, mtime=clock() - 10)
    gone = write_request(tmp_path, "run1__2__24__100__24", mtime=clock() - 10)
    real_glob = type(gone.parent).glob

    def glob(self, pattern):
        found = list(real_glob(self, pattern))
        if pattern == "*.csv":
            gone.unlink(missing_ok=True)
        return found

    monkeypatch.setattr(type(gone.parent), "glob", glob)
    handled, _ = run(tmp_path, clock=clock)
    assert handled == 1


def test_serve_deletes_old_tmp_files(tmp_path):
    clock = Clock()
    results = tmp_path / "results"
    results.mkdir()
    stale = results / "x.otio.tmp"
    stale.write_text("{")
    os.utime(stale, (clock() - 100, clock() - 100))
    run(tmp_path, clock=clock, keep=50.0)
    assert not stale.exists()
