import numpy as np
import pytest
from synth import synth_song

from davinci_scripts.beats.bars import Bars
from davinci_scripts.beats.phrases import (
    THRESHOLD,
    bar_features,
    confidence,
    find_phrases,
    group_stretch,
    novelty,
    offset_score,
)


def phrases_for(song, confident=None):
    starts = song.downbeats
    flags = np.ones(len(starts), bool) if confident is None else confident
    skipped = []
    bars = Bars(starts, flags, 4, skipped, float(flags.mean()))
    return find_phrases(bars, bar_features(song.signal, song.sr, starts))


def test_8_bar_sections():
    song = synth_song(bars=48, section_bars=8, pickup_beats=0)
    p = phrases_for(song)
    assert np.allclose(p.phrases, song.downbeats[[0, 8, 16, 24, 32, 40]], atol=0.01)
    assert np.allclose(
        p.half_phrases, song.downbeats[[4, 12, 20, 28, 36, 44]], atol=0.01
    )
    assert 0.5 < p.phrase_confidence < 0.8
    assert p.half_confidence == p.phrase_confidence
    assert p.skipped == []


def test_4_bar_sections_give_half_phrases_only():
    song = synth_song(bars=32, section_bars=4)
    p = phrases_for(song)
    assert len(p.phrases) == 0
    assert np.allclose(p.half_phrases, song.downbeats[::4], atol=0.01)
    assert p.phrase_confidence == 0.0
    assert p.half_confidence > 0.5


def test_no_structure_no_phrases():
    p = phrases_for(synth_song(bars=48, section_bars=None))
    assert len(p.phrases) == 0 and len(p.half_phrases) == 0 and p.skipped
    assert p.phrase_confidence == 0.0 and p.half_confidence == 0.0


def test_sections_offset_by_intro_bars():
    song = synth_song(bars=50, section_bars=8, intro_bars=2)
    p = phrases_for(song)
    assert np.allclose(p.phrases, song.downbeats[[2, 10, 18, 26, 34, 42]], atol=0.01)
    assert np.allclose(
        p.half_phrases, song.downbeats[[6, 14, 22, 30, 38, 46]], atol=0.01
    )


def test_4_bar_sections_offset_by_intro_bars():
    song = synth_song(bars=34, section_bars=4, intro_bars=3)
    p = phrases_for(song)
    assert len(p.phrases) == 0
    assert np.allclose(p.half_phrases, song.downbeats[3::4], atol=0.01)


def test_no_phrases_when_too_few_bars():
    p = phrases_for(synth_song(bars=6, section_bars=4))
    assert len(p.phrases) == 0 and len(p.half_phrases) == 0
    assert p.skipped


def test_16_bars_is_enough_for_8_bar_grouping():
    song = synth_song(bars=16, section_bars=8)
    p = phrases_for(song)
    assert np.allclose(p.phrases, song.downbeats[[0, 8]], atol=0.01)


def test_15_bars_is_too_few_for_8_bar_grouping():
    song = synth_song(bars=16, section_bars=8)
    flags = np.ones(16, bool)
    flags[15] = False
    p = phrases_for(song, flags)
    assert len(p.phrases) == 0 and len(p.half_phrases) == 0
    assert p.skipped == [(song.downbeats[0], song.downbeats[15])]


def test_stretches_are_scored_separately():
    # an unconfident bar splits the song; each side gets its own offset
    song = synth_song(bars=41, section_bars=8)
    flags = np.ones(41, bool)
    flags[20] = False
    p = phrases_for(song, flags)
    assert np.allclose(p.phrases, song.downbeats[[0, 8, 16, 24, 32, 40]], atol=0.01)
    # the second stretch starts at bar 21, where its offset is 3
    assert np.allclose(p.half_phrases, song.downbeats[[4, 12, 28, 36]], atol=0.01)


def test_short_stretch_skipped_but_long_one_kept():
    song = synth_song(bars=48, section_bars=8)
    flags = np.ones(48, bool)
    flags[5] = False  # a 5-bar stretch, then 42 bars
    p = phrases_for(song, flags)
    assert p.skipped == [(song.downbeats[0], song.downbeats[5])]
    assert np.allclose(p.phrases, song.downbeats[[8, 16, 24, 32, 40]], atol=0.01)


def test_confidence_squash():
    assert confidence(-1.0) == 0.0
    assert confidence(0.0) == 0.0
    assert confidence(THRESHOLD) == pytest.approx(0.3935, abs=1e-3)
    assert confidence(100.0) < 1.0000001
    assert confidence(2.0) > confidence(1.0)


def test_novelty_is_z_scored_and_nan_at_edges():
    song = synth_song(bars=32, section_bars=8)
    z = novelty(bar_features(song.signal, song.sr, song.downbeats))
    assert np.isnan(z[:4]).all() and np.isnan(z[-3:]).all()
    valid = z[~np.isnan(z)]
    assert valid.mean() == pytest.approx(0.0, abs=1e-9)
    assert valid.std() == pytest.approx(1.0, abs=0.01)
    assert np.nanargmax(z) in (8, 16, 24)


def test_offset_score_isolates_the_offset():
    z = np.full(32, np.nan)
    z[4:29] = -1.0
    z[8::8] = 3.0
    assert offset_score(z, 8, 0) == pytest.approx(4.0)
    assert offset_score(z, 8, 1) < 0


def test_mismatched_features_rejected():
    song = synth_song(bars=8)
    bars = Bars(song.downbeats, np.ones(8, bool), 4, [], 1.0)
    with pytest.raises(ValueError):
        find_phrases(bars, np.zeros((7, 3)))


def test_intro_longer_than_half_a_phrase():
    # offset 6: half-phrases fall on bars 2, 10, ... (before the first phrase too)
    song = synth_song(bars=54, section_bars=8, intro_bars=6)
    p = phrases_for(song)
    assert np.allclose(p.phrases, song.downbeats[6::8], atol=0.01)
    assert np.allclose(p.half_phrases, song.downbeats[2::8], atol=0.01)


def test_tiny_periodic_differences_are_not_structure():
    # near-identical bars but for a tiny change every 8 bars
    features = np.ones((48, 6)) + 1e-4 * np.random.default_rng(0).random((48, 6))
    features[:, 0] += 1e-3 * ((np.arange(48) // 8) % 2)
    assert group_stretch(features) is None
