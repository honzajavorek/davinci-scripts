import os
import sys
from pathlib import Path

from analysis_builders import analysis, level
from fake_resolve import FakeMediaPool, FakeMediaPoolItem, FakeProject, FakeResolve

from davinci_scripts.install import install
from davinci_scripts.resolve import run

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "resolve" / "Utility" / "Beat Markers.py"


def make_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "resolve" / "Utility").mkdir(parents=True)
    return repo


def test_install_creates_link(tmp_path):
    repo = make_repo(tmp_path)
    scripts = tmp_path / "Scripts"

    link = install(repo, scripts)

    assert link == scripts / "Utility" / "davinci-scripts"
    assert link.is_symlink()
    assert os.readlink(link) == str(repo / "resolve" / "Utility")


def test_install_is_idempotent(tmp_path):
    repo = make_repo(tmp_path)
    scripts = tmp_path / "Scripts"

    first = install(repo, scripts)
    second = install(repo, scripts)

    assert second == first
    assert os.readlink(second) == str(repo / "resolve" / "Utility")
    assert sorted(p.name for p in (scripts / "Utility").iterdir()) == [
        "davinci-scripts"
    ]


def test_install_refuses_foreign_file(tmp_path):
    repo = make_repo(tmp_path)
    scripts = tmp_path / "Scripts"
    (scripts / "Utility").mkdir(parents=True)
    foreign = scripts / "Utility" / "davinci-scripts"
    foreign.write_text("mine")

    try:
        install(repo, scripts)
    except FileExistsError:
        pass
    else:
        raise AssertionError("expected FileExistsError")

    assert not foreign.is_symlink()
    assert foreign.read_text() == "mine"


def test_install_refuses_link_to_another_folder(tmp_path):
    repo = make_repo(tmp_path)
    scripts = tmp_path / "Scripts"
    (scripts / "Utility").mkdir(parents=True)
    other = tmp_path / "other-checkout"
    other.mkdir()
    link = scripts / "Utility" / "davinci-scripts"
    link.symlink_to(other)

    try:
        install(repo, scripts)
    except FileExistsError:
        pass
    else:
        raise AssertionError("expected FileExistsError")

    assert os.readlink(link) == str(other)


def test_menu_script_runs_main(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "path", list(sys.path))
    clip = FakeMediaPoolItem("Clip", fps="25", frames="1000")
    resolve = FakeResolve("media", FakeProject(FakeMediaPool([clip])))
    monkeypatch.setattr(
        run,
        "analyse",
        lambda path, repo: analysis(level("beat", [1.0, 2.0]), level("bar", [1.0])),
    )
    script = {"__file__": str(SCRIPT), "__name__": "beat_markers", "resolve": resolve}

    exec(compile(SCRIPT.read_text(), str(SCRIPT), "exec"), script)  # noqa: S102

    assert clip.markers[25]["name"] == "Bar 1"
    assert clip.markers[50]["name"] == "Beat"
    assert "beat 1, bar 1" in capsys.readouterr().out
