import subprocess
import wave

import numpy as np
import pytest
from synth import synth_song, write_wav

from davinci_scripts.beats.audio import SAMPLE_RATE, AudioError, load_audio

FFMPEG = "/opt/homebrew/bin/ffmpeg"


def _wav(tmp_path, bars=2):
    song = synth_song(bars=bars)
    path = tmp_path / "song.wav"
    write_wav(path, song.signal, song.sr)
    return song, path


def _ffmpeg(*args):
    subprocess.run([FFMPEG, "-v", "error", "-y", *args], check=True)


def test_write_wav_is_int16_mono(tmp_path):
    song, path = _wav(tmp_path)
    with wave.open(str(path)) as w:
        assert (w.getsampwidth(), w.getnchannels()) == (2, 1)
        assert w.getframerate() == song.sr


def test_load_audio_roundtrip_wav(tmp_path):
    song, path = _wav(tmp_path)
    audio = load_audio(path)
    assert audio.dtype == np.float32 and audio.ndim == 1
    assert abs(len(audio) - len(song.signal)) <= 0.01 * len(song.signal)
    assert np.abs(audio).max() > 0.1 and np.abs(audio).max() <= 1.0


def test_load_audio_resamples(tmp_path):
    song, path = _wav(tmp_path)
    audio = load_audio(path, sr=11025)
    assert abs(len(audio) - len(song.signal) / 2) <= 0.01 * len(audio)


def test_load_audio_from_video_container(tmp_path):
    song, wav = _wav(tmp_path)
    mp4 = tmp_path / "clip.mp4"
    _ffmpeg(
        "-f", "lavfi", "-i", "color=black:s=64x64:r=10",
        "-i", str(wav), "-shortest", "-c:v", "libx264", "-c:a", "aac", str(mp4),
    )  # fmt: skip
    audio = load_audio(mp4)
    assert audio.dtype == np.float32
    assert abs(len(audio) - len(song.signal)) <= 0.05 * len(song.signal)
    assert np.abs(audio).max() > 0.1


def test_load_audio_missing_file_raises(tmp_path):
    with pytest.raises(AudioError):
        load_audio(tmp_path / "nope.wav")


def test_load_audio_without_audio_stream_raises(tmp_path):
    mp4 = tmp_path / "silent.mp4"
    _ffmpeg(
        "-f", "lavfi", "-i", "color=black:s=64x64:r=10:d=1",
        "-c:v", "libx264", str(mp4),
    )  # fmt: skip
    with pytest.raises(AudioError, match="no audio"):
        load_audio(mp4)


def test_load_audio_garbage_file_raises(tmp_path):
    path = tmp_path / "junk.mp4"
    path.write_bytes(b"not media")
    with pytest.raises(AudioError):
        load_audio(path)


def test_default_sample_rate():
    assert SAMPLE_RATE == 22050
