"""Set up the shared folder and the launchd helper, and hand the Lua script to Finder"""

import os
import plistlib
import shutil
import subprocess
from pathlib import Path

from davinci_scripts.helper.serve import ROOT

LABEL = "davinci-scripts.serve"
UV = "/opt/homebrew/bin/uv"
LOG = Path.home() / "Library/Logs/davinci-scripts.log"
AGENTS = Path.home() / "Library/LaunchAgents"
RESOLVE_SCRIPTS = (
    Path.home()
    / "Library/Containers/com.blackmagic-design.DaVinciResolveLite/Data"
    / "Library/Application Support/Fusion/Scripts"
)
OLD_SCRIPTS = (
    Path.home()
    / "Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts/Utility"
)
OLD_NAMES = ("davinci-scripts", "Beat Markers.py")
LUA_NAME = "Beat Markers.lua"

MANUAL_STEP = (
    "In the Finder windows, Option-drag Beat Markers.lua into the Utility folder "
    "(create it if missing), then restart DaVinci Resolve."
)


def agent_plist(repo: Path, root: Path, log: Path) -> dict:
    """The launchd agent that runs the helper whenever a request appears"""
    return {
        "Label": LABEL,
        "ProgramArguments": [
            UV,
            "run",
            "--project",
            str(repo),
            "davinci-scripts",
            "serve",
        ],
        "WatchPaths": [str(root / "requests")],
        "StandardOutPath": str(log),
        "StandardErrorPath": str(log),
        "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/bin:/bin"},
        "ThrottleInterval": 1,
    }


def old_links(old_scripts: Path, repo: Path) -> list[Path]:
    """The leftovers of the old install: symlinks into the repo, nothing else"""
    repo = repo.resolve()
    found = []
    for name in OLD_NAMES:
        entry = old_scripts / name
        if entry.is_symlink() and entry.resolve().is_relative_to(repo):
            found.append(entry)
    return found


def report_lines(
    root: Path, plist: Path, removed: list[Path], opened: bool
) -> list[str]:
    """The lines to print after an install"""
    lines = [
        f"Prepared {root} (requests, results) and copied {LUA_NAME} there",
        f"Started the helper {LABEL} ({plist})",
    ]
    lines += [f"Removed the old link {link}" for link in removed]
    if opened:
        lines.append(MANUAL_STEP)
    else:
        lines.append(
            f"Could not open the Finder windows. Open {root} and {RESOLVE_SCRIPTS} "
            "yourself (the second exists once Resolve has run), "
            f"then Option-drag {LUA_NAME} into the Utility folder and restart DaVinci Resolve."
        )
    return lines


def install(
    repo: Path,
    root: Path = ROOT,
    agents: Path = AGENTS,
    old_scripts: Path = OLD_SCRIPTS,
    run=subprocess.run,
) -> list[str]:
    """Set everything up and return the lines to print"""
    (root / "requests").mkdir(parents=True, exist_ok=True)
    (root / "results").mkdir(parents=True, exist_ok=True)
    lua = root / LUA_NAME
    shutil.copyfile(repo / "resolve" / "Utility" / LUA_NAME, lua)

    agents.mkdir(parents=True, exist_ok=True)
    plist = agents / f"{LABEL}.plist"
    plist.write_bytes(plistlib.dumps(agent_plist(repo, root, LOG)))

    domain = f"gui/{os.getuid()}"
    # Not loaded is the expected case on a first install
    run(["launchctl", "bootout", f"{domain}/{LABEL}"], check=False)
    run(["launchctl", "bootstrap", domain, str(plist)], check=True)

    removed = old_links(old_scripts, repo)
    for link in removed:
        link.unlink()

    try:
        run(["open", "-R", str(lua)], check=True)
        run(["open", str(RESOLVE_SCRIPTS)], check=True)
        opened = True
    except subprocess.CalledProcessError:
        opened = False  # the Resolve folder may not exist until Resolve has run once
    return report_lines(root, plist, removed, opened)
