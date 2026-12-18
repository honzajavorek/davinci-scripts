"""Set up the shared folder and the launchd helper, and hand the Lua script to Finder"""

import os
import plistlib
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

from davinci_scripts.helper.serve import ROOT

LABEL = "davinci-scripts.serve"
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
LAUNCHER = "davinci-scripts-helper"
OLD_FOLDER = Path.home() / "Movies" / "davinci-scripts"
OLD_FOLDER_CONTENT = {LUA_NAME, "requests", "results"}

MANUAL_STEP = (
    "In the Finder windows, Option-drag Beat Markers.lua into the Utility folder "
    "(create it if missing), then restart DaVinci Resolve."
)


def agent_plist(repo: Path, root: Path, log: Path) -> dict:
    """The launchd agent that runs the helper whenever a request appears"""
    return {
        "Label": LABEL,
        "ProgramArguments": [str(repo / "bin" / LAUNCHER)],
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


def read_folder(folder: Path) -> dict[str, list[str] | None]:
    """The entries of a folder: a file maps to None, a folder to the names inside it"""
    return {
        entry.name: sorted(child.name for child in entry.iterdir())
        if entry.is_dir() and not entry.is_symlink()
        else None
        for entry in folder.iterdir()
    }


def old_folder_problem(listing: dict[str, list[str] | None]) -> str | None:
    """Why the old shared folder must stay, or None when only the old install's leftovers are in it"""
    unknown = sorted(set(listing) - OLD_FOLDER_CONTENT)
    if unknown:
        return f"it holds other files: {', '.join(unknown)}"
    for name in ("requests", "results"):
        if name in listing and listing[name] != []:
            return f"{name} is not an empty folder"
    return None


def report_lines(
    root: Path,
    plist: Path,
    removed: list[Path],
    opened: bool,
    old_folder_notes: Sequence[str] = (),
) -> list[str]:
    """The lines to print after an install"""
    lines = [
        f"Prepared {root} (requests, results) and copied {LUA_NAME} there",
        f"Started the helper {LABEL} ({plist})",
    ]
    lines += [f"Removed the old link {link}" for link in removed]
    lines += old_folder_notes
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
    old_folder: Path = OLD_FOLDER,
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

    old_folder_notes = []
    if old_folder.is_dir():
        problem = old_folder_problem(read_folder(old_folder))
        if problem is None:
            run(["/usr/bin/trash", str(old_folder)], check=True)
            old_folder_notes.append(f"Moved the old folder {old_folder} to the Trash")
        else:
            old_folder_notes.append(
                f"Left the old folder {old_folder} where it is, {problem}"
            )

    try:
        run(["open", "-R", str(lua)], check=True)
        run(["open", str(RESOLVE_SCRIPTS)], check=True)
        opened = True
    except subprocess.CalledProcessError:
        opened = False  # the Resolve folder may not exist until Resolve has run once
    return report_lines(root, plist, removed, opened, old_folder_notes)
