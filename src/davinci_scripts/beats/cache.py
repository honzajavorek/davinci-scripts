"""Store analysis results on disk, keyed by file identity and analysis version"""

import hashlib
import json
import os
import tempfile
from pathlib import Path

from davinci_scripts.beats.analysis import ANALYSIS_VERSION
from davinci_scripts.beats.audio import AudioError

DEFAULT_DIR = Path.home() / "Library" / "Caches" / "davinci-scripts"


class CacheError(Exception):
    """A cache file that cannot be used"""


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
    try:
        data = json.loads(file.read_text())
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise CacheError(
            f"corrupt cache file {file}: {error}; delete it or use --no-cache"
        ) from error
    if not isinstance(data, dict):
        raise CacheError(f"corrupt cache file {file}: not a JSON object; delete it")
    return data


def store(key: str, analysis: dict) -> None:
    """Write atomically, so an interrupted write never leaves a partial file"""
    directory = cache_dir()
    directory.mkdir(parents=True, exist_ok=True)
    descriptor, temp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w") as handle:
            json.dump(analysis, handle)
        os.replace(temp, directory / f"{key}.json")
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise
