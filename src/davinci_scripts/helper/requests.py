"""Parse the requests that the Resolve script leaves for the helper"""

import csv
import io
import re
from dataclasses import dataclass
from pathlib import Path

from davinci_scripts.helper.markers import parse_fps

# Resolve's rate with its space turned into a dash
RATE = r"[0-9]+(?:\.[0-9]+)?(?:-DF)?"

STEM = re.compile(
    r"(?P<run>[0-9A-Za-z-]+)"
    r"__(?P<index>[1-9][0-9]*)"
    r"__(?P<clip_rate>" + RATE + r")"
    r"__(?P<timeline_rate>" + RATE + r")"
)

REQUIRED_COLUMNS = ("File Name", "Clip Directory", "Duration TC")


def _fps_name(dashed: str) -> str:
    """Resolve's frame rate name from its dashed form in a request name, raising for an unknown rate"""
    name = dashed.replace("-", " ")
    parse_fps(name)
    return name


@dataclass(frozen=True)
class Request:
    stem: str
    run: str
    index: int
    clip_fps: str  # Resolve's name for the rate, e.g. "29.97 DF"
    timeline_fps: str

    @property
    def clip_rate(self) -> float:
        return parse_fps(self.clip_fps)

    @property
    def timeline_rate(self) -> float:
        return parse_fps(self.timeline_fps)


def parse_stem(stem: str) -> Request:
    """The run, clip index, clip frame rate and timeline frame rate in a request name"""
    match = STEM.fullmatch(stem)
    if match is None:
        raise ValueError(f"Not a request name: {stem!r}")
    return Request(
        stem=stem,
        run=match["run"],
        index=int(match["index"]),
        clip_fps=_fps_name(match["clip_rate"]),
        timeline_fps=_fps_name(match["timeline_rate"]),
    )


@dataclass(frozen=True)
class ClipInfo:
    path: Path
    duration_tc: str


def clip_info(csv_bytes: bytes) -> ClipInfo:
    """The media file and duration timecode of the one clip in a Resolve metadata export"""
    reader = csv.DictReader(io.StringIO(csv_bytes.decode("utf-16")))
    fieldnames = reader.fieldnames or []
    missing = [name for name in REQUIRED_COLUMNS if name not in fieldnames]
    if missing:
        raise ValueError(f"Missing columns: {', '.join(missing)}")
    rows = list(reader)
    if len(rows) != 1:
        raise ValueError(f"Expected one data row, found {len(rows)}")
    row = rows[0]
    for name in REQUIRED_COLUMNS:
        if not row[name]:
            raise ValueError(f"Empty value in column {name!r}")
    return ClipInfo(Path(row["Clip Directory"]) / row["File Name"], row["Duration TC"])
