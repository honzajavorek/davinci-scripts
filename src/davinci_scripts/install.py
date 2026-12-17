"""Link the Resolve menu scripts into Resolve's Scripts folder"""

import os
from pathlib import Path

SCRIPTS_DIR = (
    Path.home()
    / "Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts"
)
LINK_NAME = "davinci-scripts"


def install(repo: Path, scripts_dir: Path = SCRIPTS_DIR) -> Path:
    """Link repo/resolve/Utility as Utility/davinci-scripts in the scripts folder"""
    target = repo / "resolve" / "Utility"
    folder = scripts_dir / "Utility"
    link = folder / LINK_NAME
    if link.is_symlink() and os.readlink(link) == str(target):
        return link
    if os.path.lexists(link):
        raise FileExistsError(f"{link} exists and is not a link to {target}")
    folder.mkdir(parents=True, exist_ok=True)
    link.symlink_to(target, target_is_directory=True)
    return link
