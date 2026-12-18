import json
from pathlib import Path

from click.testing import CliRunner
from synth import synth_song, write_wav

from davinci_scripts import cli
from davinci_scripts.beats import cache
from davinci_scripts.beats.audio import SAMPLE_RATE
from davinci_scripts.beats.detect import Detector

LEVELS = ["beat", "bar", "half-phrase", "phrase"]


def make_wav(tmp_path):
    path = tmp_path / "song.wav"
    write_wav(path, synth_song(bars=8).signal, SAMPLE_RATE)
    return path


def use_cache_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("DAVINCI_SCRIPTS_CACHE", str(tmp_path / "cache"))


def count_detector_runs(monkeypatch):
    runs = []

    class CountingDetector(Detector):
        def __init__(self, *args, **kwargs):
            runs.append(1)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(cli, "Detector", CountingDetector)
    return runs


def test_cli_prints_json(tmp_path, monkeypatch):
    use_cache_dir(tmp_path, monkeypatch)
    result = CliRunner().invoke(cli.main, ["beats", str(make_wav(tmp_path))])
    assert result.exit_code == 0
    analysis = json.loads(result.stdout)
    assert [level["level"] for level in analysis["levels"]] == LEVELS
    assert len(analysis["levels"][0]["times"]) > 0


def test_cli_cache_hit(tmp_path, monkeypatch):
    use_cache_dir(tmp_path, monkeypatch)
    runs = count_detector_runs(monkeypatch)
    wav = str(make_wav(tmp_path))
    first = CliRunner().invoke(cli.main, ["beats", wav])
    second = CliRunner().invoke(cli.main, ["beats", wav])
    assert first.exit_code == second.exit_code == 0
    assert second.stdout == first.stdout
    assert len(runs) == 1


def test_cli_no_cache_runs_detector_again(tmp_path, monkeypatch):
    use_cache_dir(tmp_path, monkeypatch)
    runs = count_detector_runs(monkeypatch)
    wav = str(make_wav(tmp_path))
    CliRunner().invoke(cli.main, ["beats", wav])
    result = CliRunner().invoke(cli.main, ["beats", wav, "--no-cache"])
    assert result.exit_code == 0
    assert len(runs) == 2


def test_cli_audio_error_exit_2(tmp_path, monkeypatch):
    use_cache_dir(tmp_path, monkeypatch)
    missing = tmp_path / "missing.wav"
    result = CliRunner().invoke(cli.main, ["beats", str(missing)])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert "missing.wav" in result.stderr
    assert "No such file or directory" in result.stderr


def test_cli_corrupt_cache_exit_2(tmp_path, monkeypatch):
    use_cache_dir(tmp_path, monkeypatch)
    wav = make_wav(tmp_path)
    cache_file = tmp_path / "cache" / f"{cache.key(wav)}.json"
    cache_file.parent.mkdir()
    cache_file.write_text("{not json")
    result = CliRunner().invoke(cli.main, ["beats", str(wav)])
    assert result.exit_code == 2
    assert result.stdout == ""
    assert cache_file.name in result.stderr


def test_cli_serve(monkeypatch):
    calls = []

    def fake_analysis(path, use_cache):
        analyses.append((path, use_cache))
        return {}

    analyses = []
    monkeypatch.setattr(cli, "_analysis", fake_analysis)

    def fake_serve(root, analyse):
        calls.append(root)
        analyse(Path("song.wav"))
        return 2

    monkeypatch.setattr(cli, "serve", fake_serve)
    result = CliRunner().invoke(cli.main, ["serve"])
    assert result.exit_code == 0
    assert result.stdout.strip() == "handled 2 request(s)"
    assert calls == [cli.ROOT]
    assert analyses == [(Path("song.wav"), True)]
