"""Beat Markers: put beat, bar and phrase markers on the selected clips"""

import os
import sys
from pathlib import Path

SCRIPTS_DIR = (
    Path.home()
    / "Library/Application Support/Blackmagic Design/DaVinci Resolve/Fusion/Scripts"
)

try:
    HERE = Path(os.path.realpath(__file__))
except NameError:
    # Resolve may not set __file__; the install link leads back to this file
    HERE = Path(
        os.path.realpath(
            SCRIPTS_DIR / "Utility" / "davinci-scripts" / "Beat Markers.py"
        )
    )
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "src"))

from davinci_scripts.resolve import run

run.main(resolve, REPO)  # noqa: F821
