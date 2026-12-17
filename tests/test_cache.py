import os

import pytest

from davinci_scripts.beats import cache
from davinci_scripts.beats.audio import AudioError


def make_file(path, content=b"abcd", mtime_ns=1_000_000_000):
    path.write_bytes(content)
    os.utime(path, ns=(mtime_ns, mtime_ns))
    return path


def test_key_is_stable_for_unchanged_file(tmp_path):
    path = make_file(tmp_path / "a.wav")
    assert cache.key(path) == cache.key(path)


def test_key_changes_with_size(tmp_path):
    path = make_file(tmp_path / "a.wav", b"abcd")
    before = cache.key(path)
    make_file(path, b"abcdefgh")
    assert cache.key(path) != before


def test_key_changes_with_mtime(tmp_path):
    path = make_file(tmp_path / "a.wav", mtime_ns=1_000_000_000)
    before = cache.key(path)
    os.utime(path, ns=(2_000_000_000, 2_000_000_000))
    assert cache.key(path) != before


def test_key_changes_with_analysis_version(tmp_path, monkeypatch):
    path = make_file(tmp_path / "a.wav")
    before = cache.key(path)
    monkeypatch.setattr(cache, "ANALYSIS_VERSION", cache.ANALYSIS_VERSION + 1)
    assert cache.key(path) != before


def test_key_missing_file_raises_audio_error(tmp_path):
    with pytest.raises(AudioError):
        cache.key(tmp_path / "missing.wav")


def test_store_then_load(tmp_path, monkeypatch):
    monkeypatch.setenv("DAVINCI_SCRIPTS_CACHE", str(tmp_path / "cache"))
    assert cache.load("abc") is None
    cache.store("abc", {"version": 1, "levels": []})
    assert cache.load("abc") == {"version": 1, "levels": []}
    assert cache.load("other") is None


@pytest.mark.parametrize("content", ["{not json", "[1, 2]", ""])
def test_load_corrupt_file_raises_cache_error(tmp_path, monkeypatch, content):
    monkeypatch.setenv("DAVINCI_SCRIPTS_CACHE", str(tmp_path))
    (tmp_path / "abc.json").write_text(content)
    with pytest.raises(cache.CacheError, match=r"abc\.json"):
        cache.load("abc")


def test_store_replaces_file_and_leaves_no_temp_file(tmp_path, monkeypatch):
    monkeypatch.setenv("DAVINCI_SCRIPTS_CACHE", str(tmp_path))
    (tmp_path / "abc.json").write_text("old")
    cache.store("abc", {"version": 1})
    assert cache.load("abc") == {"version": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["abc.json"]


def test_store_failure_keeps_old_file_and_no_temp_file(tmp_path, monkeypatch):
    monkeypatch.setenv("DAVINCI_SCRIPTS_CACHE", str(tmp_path))
    (tmp_path / "abc.json").write_text('{"version": 0}')

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr(cache.os, "replace", fail)
    with pytest.raises(OSError):
        cache.store("abc", {"version": 1})
    assert cache.load("abc") == {"version": 0}
    assert [p.name for p in tmp_path.iterdir()] == ["abc.json"]
