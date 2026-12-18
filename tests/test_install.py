import os
import plistlib
import subprocess
from pathlib import Path

import pytest

from davinci_scripts.install import (
    LABEL,
    LAUNCHER,
    MANUAL_STEP,
    RESOLVE_SCRIPTS,
    agent_plist,
    install,
    old_folder_problem,
    old_links,
    read_folder,
    report_lines,
)


class FakeRun:
    def __init__(self, bootout_code=0, failing=None):
        self.calls = []
        self.bootout_code = bootout_code
        self.failing = failing

    def __call__(self, args, check=False, **kwargs):
        self.calls.append(list(args))
        code = self.bootout_code if args[1] == "bootout" else 0
        if args[0] == self.failing or args[1] == self.failing:
            code = 1
        if check and code:
            raise subprocess.CalledProcessError(code, args)
        return subprocess.CompletedProcess(args, code)


def make_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "resolve" / "Utility").mkdir(parents=True)
    (repo / "resolve" / "Utility" / "Beat Markers.lua").write_text("-- lua\n")
    return repo


def run_install(tmp_path, run=None):
    run = run or FakeRun()
    repo = make_repo(tmp_path)
    root = tmp_path / "shared"
    agents = tmp_path / "agents"
    lines = install(
        repo, root, agents, tmp_path / "old", tmp_path / "old-shared", run=run
    )
    return repo, root, agents, run, lines


def test_agent_plist():
    assert agent_plist(Path("/r"), Path("/shared"), Path("/log")) == {
        "Label": "davinci-scripts.serve",
        "ProgramArguments": ["/r/bin/davinci-scripts-helper"],
        "WatchPaths": ["/shared/requests"],
        "StandardOutPath": "/log",
        "StandardErrorPath": "/log",
        "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/bin:/bin"},
        "ThrottleInterval": 1,
    }


def test_install_creates_folders_copies_script_writes_plist(tmp_path):
    repo, root, agents, _, _ = run_install(tmp_path)

    assert (root / "requests").is_dir()
    assert (root / "results").is_dir()
    assert (root / "Beat Markers.lua").read_text() == "-- lua\n"
    with open(agents / f"{LABEL}.plist", "rb") as file:
        assert plistlib.load(file)["ProgramArguments"] == [
            str(repo / "bin" / "davinci-scripts-helper")
        ]


def test_install_runs_launchctl_and_open_in_order(tmp_path):
    _, root, agents, run, _ = run_install(tmp_path)
    domain = f"gui/{os.getuid()}"

    assert run.calls == [
        ["launchctl", "bootout", f"{domain}/{LABEL}"],
        ["launchctl", "bootstrap", domain, str(agents / f"{LABEL}.plist")],
        ["open", "-R", str(root / "Beat Markers.lua")],
        ["open", str(RESOLVE_SCRIPTS)],
    ]


def test_install_survives_bootout_failure(tmp_path):
    _, _, _, run, lines = run_install(tmp_path, FakeRun(bootout_code=3))

    assert len(run.calls) == 4
    assert "Option-drag" in lines[-1]


def test_install_raises_when_bootstrap_fails(tmp_path):
    with pytest.raises(subprocess.CalledProcessError):
        run_install(tmp_path, FakeRun(failing="bootstrap"))


def test_install_reports_when_open_fails(tmp_path):
    _, root, _, run, lines = run_install(tmp_path, FakeRun(failing="open"))

    assert [call[0] for call in run.calls].count("open") == 1
    assert any("Started the helper" in line for line in lines)
    assert "Could not open" in lines[-1]
    assert str(root) in lines[-1]
    assert str(RESOLVE_SCRIPTS) in lines[-1]


def test_report_lines(tmp_path):
    root, plist = tmp_path / "shared", tmp_path / "a.plist"
    removed = [tmp_path / "old"]
    shown = report_lines(root, plist, removed, opened=True)
    assert shown[0].startswith(f"Prepared {root}")
    assert f"Removed the old link {removed[0]}" in shown
    assert shown[-1] == MANUAL_STEP
    assert "Could not open" in report_lines(root, plist, [], opened=False)[-1]


def test_install_twice_is_fine(tmp_path):
    repo, root, agents, run, _ = run_install(tmp_path)
    install(repo, root, agents, tmp_path / "old", tmp_path / "old-shared", run=run)

    assert len(run.calls) == 8
    assert (root / "Beat Markers.lua").read_text() == "-- lua\n"


def test_install_removes_old_links(tmp_path):
    repo = make_repo(tmp_path)
    old = tmp_path / "old"
    old.mkdir()
    (old / "davinci-scripts").symlink_to(repo / "resolve" / "Utility")
    install(repo, tmp_path / "s", tmp_path / "a", old, tmp_path / "none", run=FakeRun())

    assert not os.path.lexists(old / "davinci-scripts")


def test_old_links_only_repo_symlinks(tmp_path):
    repo = make_repo(tmp_path)
    old = tmp_path / "old"
    old.mkdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (old / "davinci-scripts").symlink_to(repo / "resolve" / "Utility")
    (old / "Beat Markers.py").write_text("real file")
    assert old_links(old, repo) == [old / "davinci-scripts"]

    (old / "davinci-scripts").unlink()
    (old / "davinci-scripts").symlink_to(elsewhere)
    assert old_links(old, repo) == []
    assert old_links(tmp_path / "missing", repo) == []


def test_launcher_is_executable_and_runs_uv_with_the_repo():
    launcher = Path(__file__).parent.parent / "bin" / "davinci-scripts-helper"
    text = launcher.read_text()

    assert launcher.name == LAUNCHER
    assert os.access(launcher, os.X_OK)
    assert text.startswith("#!/bin/sh\n")
    assert (
        'exec /opt/homebrew/bin/uv run --project "$repo" davinci-scripts serve' in text
    )


def make_old_folder(tmp_path, names=("Beat Markers.lua", "requests", "results")):
    old = tmp_path / "old-shared"
    old.mkdir()
    for name in names:
        if name == "Beat Markers.lua":
            (old / name).write_text("-- lua\n")
        else:
            (old / name).mkdir()
    return old


def test_install_trashes_the_old_folder(tmp_path):
    old = make_old_folder(tmp_path)
    _, _, _, run, lines = run_install(tmp_path)

    assert ["/usr/bin/trash", str(old)] in run.calls
    assert any(f"Moved the old folder {old} to the Trash" in line for line in lines)


def test_install_trashes_an_old_folder_with_fewer_entries(tmp_path):
    old = make_old_folder(tmp_path, names=("requests",))
    _, _, _, run, _ = run_install(tmp_path)

    assert ["/usr/bin/trash", str(old)] in run.calls


def test_install_leaves_the_old_folder_with_other_files(tmp_path):
    old = make_old_folder(tmp_path)
    (old / "notes.txt").write_text("mine")
    _, _, _, run, lines = run_install(tmp_path)

    assert not any(call[0] == "/usr/bin/trash" for call in run.calls)
    assert any(str(old) in line and "left" in line.lower() for line in lines)


def test_install_leaves_the_old_folder_with_pending_requests(tmp_path):
    old = make_old_folder(tmp_path)
    (old / "requests" / "a.json").write_text("{}")
    _, _, _, run, lines = run_install(tmp_path)

    assert not any(call[0] == "/usr/bin/trash" for call in run.calls)
    assert any("requests" in line and "left" in line.lower() for line in lines)


def test_install_ignores_a_missing_old_folder(tmp_path):
    _, _, _, run, lines = run_install(tmp_path)

    assert not any(call[0] == "/usr/bin/trash" for call in run.calls)
    assert not any("old folder" in line for line in lines)


def test_install_raises_when_trash_fails(tmp_path):
    make_old_folder(tmp_path)
    with pytest.raises(subprocess.CalledProcessError):
        run_install(tmp_path, FakeRun(failing="/usr/bin/trash"))


def test_old_folder_problem():
    ok = {"Beat Markers.lua": None, "requests": [], "results": []}
    assert old_folder_problem(ok) is None
    assert old_folder_problem({"results": []}) is None
    assert "notes.txt" in old_folder_problem({**ok, "notes.txt": None})
    assert "requests" in old_folder_problem({**ok, "requests": ["a.json"]})
    assert "results" in old_folder_problem({**ok, "results": ["b.json"]})
    assert "requests" in old_folder_problem({**ok, "requests": None})


def test_read_folder(tmp_path):
    old = make_old_folder(tmp_path)
    (old / "requests" / "a.json").write_text("{}")

    assert read_folder(old) == {
        "Beat Markers.lua": None,
        "requests": ["a.json"],
        "results": [],
    }
