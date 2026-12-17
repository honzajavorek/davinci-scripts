"""Store analysis results on disk, keyed by file identity and analysis version"""

import hashlib
import json
import os
from pathlib import Path

from davinci_scripts.beats.analysis import ANALYSIS_VERSION
from davinci_scripts.beats.audio import AudioError

DEFAULT_DIR = Path.home() / "Library" / "Caches" / "davinci-scripts"


def cache_dir() -> Path:
    override = os.environ.get("DAVINCI_SCRIPTS_CACHE")
    return Path(override) if override else DEFAULT_DIR


def key(path: Path) -> str:
    """Hash of the resolved path, size, mtime and analysis version"""
    resolved = Path(path).resolve()
    try:
        stat = resolved.stat()
    except OSError as error:
        raise AudioError(f"cannot read {path}: {error.strerror}") from error
    text = f"{ANALYSIS_VERSION}\n{resolved}\n{stat.st_size}\n{stat.st_mtime_ns}"
    return hashlib.sha256(text.encode()).hexdigest()


def load(key: str) -> dict | None:
    file = cache_dir() / f"{key}.json"
    if not file.is_file():
        return None
    return json.loads(file.read_text())


def store(key: str, analysis: dict) -> None:
    directory = cache_dir()
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{key}.json").write_text(json.dumps(analysis))
