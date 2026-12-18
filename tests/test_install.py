import os
import plistlib
import subprocess
from pathlib import Path

import pytest

from davinci_scripts.install import (
    LABEL,
    MANUAL_STEP,
    RESOLVE_SCRIPTS,
    UV,
    agent_plist,
    install,
    old_links,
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
    lines = install(repo, root, agents, tmp_path / "old", run=run)
    return repo, root, agents, run, lines


def test_agent_plist():
    assert agent_plist(Path("/r"), Path("/shared"), Path("/log")) == {
        "Label": "davinci-scripts.serve",
        "ProgramArguments": [UV, "run", "--project", "/r", "davinci-scripts", "serve"],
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
        assert plistlib.load(file)["ProgramArguments"][3] == str(repo)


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
    install(repo, root, agents, tmp_path / "old", run=run)

    assert len(run.calls) == 8
    assert (root / "Beat Markers.lua").read_text() == "-- lua\n"


def test_install_removes_old_links(tmp_path):
    repo = make_repo(tmp_path)
    old = tmp_path / "old"
    old.mkdir()
    (old / "davinci-scripts").symlink_to(repo / "resolve" / "Utility")
    install(repo, tmp_path / "s", tmp_path / "a", old, run=FakeRun())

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
