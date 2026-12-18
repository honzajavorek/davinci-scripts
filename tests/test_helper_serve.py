import json
import os

from analysis_builders import analysis, level

from davinci_scripts.beats.audio import AudioError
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
