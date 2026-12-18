import subprocess

import pytest

from davinci_scripts.helper.notify import failure, message, show


def test_message_success():
    title, body = message(
        "song.wav",
        {"beat": 2, "bar": 1, "half-phrase": 0, "phrase": 1},
        "meter 4; skipped none",
    )
    assert title == "Beat Markers: song.wav"
    assert body == "beat 2, bar 1, half-phrase 0, phrase 1\nmeter 4; skipped none"


def test_message_error():
    title, body = failure("song.wav", "no audio stream")
    assert title == "Beat Markers failed: song.wav"
    assert body == "no audio stream"


class Recorder:
    def __init__(self, returncode=0):
        self.calls = []
        self.returncode = returncode

    def __call__(self, args, **kwargs):
        self.calls.append((args, kwargs))
        return subprocess.CompletedProcess(args, self.returncode)


def test_show_runs_osascript_with_quoted_strings():
    run = Recorder()
    show('A "B" \\ C', 'say "hi" \\', run=run)
    args, kwargs = run.calls[0]
    assert args == [
        "osascript",
        "-e",
        'display notification "say \\"hi\\" \\\\" with title "A \\"B\\" \\\\ C"',
    ]
    assert kwargs["check"] is True
    assert kwargs["timeout"] == 10


def test_show_raises_when_osascript_fails():
    def run(args, **kwargs):
        raise subprocess.CalledProcessError(1, args)

    with pytest.raises(subprocess.CalledProcessError):
        show("t", "b", run=run)
