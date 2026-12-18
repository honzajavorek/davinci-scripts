from pathlib import Path

import pytest

from davinci_scripts.helper.markers import FPS_VALUES
from davinci_scripts.helper.requests import ClipInfo, Request, clip_info, parse_stem


def test_parse_stem():
    assert parse_stem("ab12-cd__2__29.97-DF__24") == Request(
        "ab12-cd__2__29.97-DF__24", "ab12-cd", 2, "29.97 DF", "24"
    )


def test_parse_stem_clip_rate_comes_from_the_name():
    assert parse_stem("ab__1__29.97-DF__24").clip_rate == 30000 / 1001


def test_parse_stem_drop_frame_timeline_rate():
    request = parse_stem("ab__1__24__59.94-DF")
    assert request.timeline_rate == 60000 / 1001
    assert request.clip_rate == 24.0


@pytest.mark.parametrize("name", sorted(FPS_VALUES))
def test_parse_stem_every_resolve_rate(name):
    dashed = name.replace(" ", "-")
    request = parse_stem(f"ab__1__{dashed}__{dashed}")
    assert request.clip_rate == FPS_VALUES[name]
    assert request.timeline_rate == FPS_VALUES[name]


@pytest.mark.parametrize(
    "stem",
    [
        "ab__0__24__24",
        "ab__1__24",
        "ab__1__24__10__24",
        "ab_x__1__24__24",
        "ab__1__24 DF__24",
        "ab__1__24__24 DF",
        "ab__1__24-DF__24",
        "ab__1__24__24-DF",
        "ab__1__24__7",
        "ab__1__24__24__extra",
    ],
)
def test_parse_stem_rejects(stem):
    with pytest.raises(ValueError):
        parse_stem(stem)


def _csv(text: str) -> bytes:
    return ("\ufeff" + text).encode("utf-16-le")


COLUMNS = "File Name,Clip Directory,Duration TC"


def test_clip_info():
    data = _csv(f"{COLUMNS}\nsong.wav,/media/music,00:01:00:00\n")
    assert clip_info(data) == ClipInfo(Path("/media/music/song.wav"), "00:01:00:00")


@pytest.mark.parametrize(
    "text",
    [
        "File Name,Duration TC\nsong.wav,00:01:00:00\n",
        "Clip Directory,Duration TC\n/media/music,00:01:00:00\n",
        "File Name,Clip Directory\nsong.wav,/media/music\n",
    ],
)
def test_clip_info_rejects_missing_column(text):
    with pytest.raises(ValueError):
        clip_info(_csv(text))


@pytest.mark.parametrize(
    "text",
    [f"{COLUMNS}\n", f"{COLUMNS}\na.wav,/m,00:00:01:00\nb.wav,/m,00:00:01:00\n"],
)
def test_clip_info_rejects_wrong_row_count(text):
    with pytest.raises(ValueError):
        clip_info(_csv(text))


@pytest.mark.parametrize(
    "text",
    [
        f"{COLUMNS}\n,/media/music,00:01:00:00\n",
        f"{COLUMNS}\nsong.wav,,00:01:00:00\n",
        f"{COLUMNS}\nsong.wav,/media/music,\n",
    ],
)
def test_clip_info_rejects_empty_value(text):
    with pytest.raises(ValueError):
        clip_info(_csv(text))


def test_parse_stem_accepts_mixed_case_run():
    assert parse_stem("Ab-9Z__1__24__24").run == "Ab-9Z"


def test_parse_stem_keeps_both_rates_as_resolve_names():
    request = parse_stem("ab__1__24__59.94-DF")
    assert (request.clip_fps, request.timeline_fps) == ("24", "59.94 DF")
