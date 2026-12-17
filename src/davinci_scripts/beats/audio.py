"""Decoding audio from any media file with ffmpeg"""

import subprocess
from pathlib import Path

import numpy as np

SAMPLE_RATE = 22050
FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"


class AudioError(Exception):
    """The audio of a file could not be read"""


def _run(command: list[str]) -> bytes:
    try:
        result = subprocess.run(command, check=False, capture_output=True)
    except OSError as error:
        raise AudioError(f"cannot run {command[0]}: {error}") from error
    if result.returncode != 0:
        stderr = result.stderr.decode(errors="replace").strip()
        raise AudioError(f"{Path(command[0]).name} failed: {stderr}")
    return result.stdout


def load_audio(path: Path, sr: int = SAMPLE_RATE) -> np.ndarray:
    """Decode the first audio stream to mono float32 samples at `sr`"""
    path = Path(path)
    if not path.is_file():
        raise AudioError(f"file not found: {path}")
    streams = _run(
        [FFPROBE, "-v", "error", "-select_streams", "a",
         "-show_entries", "stream=index", "-of", "csv=p=0", str(path)]
    )  # fmt: skip
    if not streams.strip():
        raise AudioError(f"no audio stream in {path}")
    raw = _run(
        [FFMPEG, "-v", "error", "-i", str(path), "-map", "0:a:0",
         "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    )  # fmt: skip
    return np.frombuffer(raw, dtype=np.float32).copy()
