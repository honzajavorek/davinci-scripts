from pathlib import Path

import pytest

from davinci_scripts.helper.requests import Request, media_path, parse_stem


def test_parse_stem():
    assert parse_stem("ab12-cd__2__29.97-DF__2352__24") == Request(
        "ab12-cd__2__29.97-DF__2352__24", "ab12-cd", 2, "29.97 DF", 2352, "24"
    )


@pytest.mark.parametrize(
    "stem",
    [
        "ab__0__24__10__24",
        "ab__1__24__10",
        "ab_x__1__24__10__24",
        "ab__1__24 DF__10__24",
        "ab__1__24__-1__24",
        "ab__1__24__10__24 DF",
        "ab__1__24__10__7",
        "ab__1__24-DF__10__24",
        "ab__1__24__10__24__extra",
    ],
)
def test_parse_stem_rejects(stem):
    with pytest.raises(ValueError):
        parse_stem(stem)


def _csv(text: str) -> bytes:
    return ("﻿" + text).encode("utf-16-le")


def test_media_path():
    data = _csv(
        "File Name,Clip Directory,Duration TC\nsong.wav,/media/music,00:01:00:00\n"
    )
    assert media_path(data) == Path("/media/music/song.wav")


def test_media_path_rejects_missing_column():
    with pytest.raises(ValueError):
        media_path(_csv("File Name,Duration TC\nsong.wav,00:01:00:00\n"))
    with pytest.raises(ValueError):
        media_path(_csv("Clip Directory,Duration TC\n/media/music,00:01:00:00\n"))


@pytest.mark.parametrize(
    "text",
    [
        "File Name,Clip Directory\n",
        "File Name,Clip Directory\na.wav,/m\nb.wav,/m\n",
    ],
)
def test_media_path_rejects_wrong_row_count(text):
    with pytest.raises(ValueError):
        media_path(_csv(text))


@pytest.mark.parametrize(
    "text",
    [
        "File Name,Clip Directory\n,/media/music\n",
        "File Name,Clip Directory\nsong.wav,\n",
    ],
)
def test_media_path_rejects_empty_value(text):
    with pytest.raises(ValueError):
        media_path(_csv(text))


def test_parse_stem_accepts_mixed_case_run():
    assert parse_stem("Ab-9Z__1__24__10__24").run == "Ab-9Z"
