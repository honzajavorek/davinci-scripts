import subprocess

import pytest
from analysis_builders import analysis, level

from davinci_scripts.helper.markers import analysis_note, plan_markers
from davinci_scripts.helper.notify import message, show
from davinci_scripts.helper.otio import error_timeline, marker_timeline


def _timeline():
    result = analysis(
        level("beat", [0.0, 0.5, 1.0, 1.5]),
        level("bar", [0.0, 1.0]),
        level("half-phrase", []),
        level("phrase", [0.0]),
    )
    markers = plan_markers(result, 24.0, 100)
    return marker_timeline(markers, analysis_note(result), 100, 24.0)


def test_message_success():
    title, body = message("song.wav", _timeline())
    assert title == "Beat Markers: song.wav"
    # frame 0 goes to the phrase, frame 24 to the bar
    assert body == "beat 2, bar 1, half-phrase 0, phrase 1\nmeter 4; skipped none"


def test_message_error():
    title, body = message("song.wav", error_timeline("no audio stream", 24.0))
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
