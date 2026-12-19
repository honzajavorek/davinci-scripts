import numpy as np
import pytest
from synth import synth_song

from davinci_scripts.beats.bars import Bars
from davinci_scripts.beats.phrases import (
    bar_changes,
    bar_features,
    find_peaks,
    find_phrases,
    place_stretch,
    robust_z,
)


def sparse_song(seed):
    lengths = [16, 16, 8, 16, 16, 8, 16, 16]
    return synth_song(
        bars=sum(lengths) + 2,
        intro_bars=2,
        section_lengths=lengths,
        busy_fraction=0.7,
        fill_fraction=0.7,
        subtle_sections=True,
        seed=seed,
    )


def steady_song(bars, section_bars, intro_bars=0, **kwargs):
    """Sections that differ by their chord only, so every change is a section change"""
    count = -(-(bars - intro_bars) // section_bars)
    return synth_song(
        bars=bars,
        intro_bars=intro_bars,
        section_lengths=[section_bars] * count,
        subtle_sections=True,
        **kwargs,
    )


def phrases_for(song, confident=None):
    starts = song.downbeats
    flags = np.ones(len(starts), bool) if confident is None else confident
    skipped = []
    bars = Bars(starts, flags, 4, skipped, float(flags.mean()))
    return find_phrases(bars, bar_features(song.signal, song.sr, starts))


def test_8_bar_sections():
    song = steady_song(48, 8)
    p = phrases_for(song)
    assert np.allclose(p.phrases, song.downbeats[::8], atol=0.01)
    assert np.allclose(p.half_phrases, song.downbeats[::4], atol=0.01)
    assert p.phrase_confidence > 0.5
    assert p.half_confidence == p.phrase_confidence
    assert p.skipped == []


def test_4_bar_sections_give_half_phrases_on_every_section():
    song = steady_song(32, 4)
    p = phrases_for(song)
    assert np.allclose(p.half_phrases, song.downbeats[::4], atol=0.01)
    assert np.allclose(p.phrases[1:] - p.phrases[:-1], 8 * 2.0, atol=0.01)


def test_no_structure_no_phrases():
    angle = np.arange(48) * 0.3  # every bar changes by the same amount
    features = 10 + np.column_stack([np.cos(angle), np.sin(angle)])
    starts = np.arange(48) * 2.0
    p = find_phrases(Bars(starts, np.ones(48, bool), 4, [], 1.0), features)
    assert len(p.phrases) == 0 and len(p.half_phrases) == 0 and p.skipped
    assert p.phrase_confidence == 0.0 and p.half_confidence == 0.0


def test_sections_offset_by_intro_bars():
    song = steady_song(50, 8, intro_bars=2)
    p = phrases_for(song)
    assert np.allclose(p.phrases, song.downbeats[2::8], atol=0.01)
    assert np.allclose(p.half_phrases, song.downbeats[2::4], atol=0.01)


def test_4_bar_sections_offset_by_intro_bars():
    song = steady_song(34, 4, intro_bars=3)
    p = phrases_for(song)
    assert np.allclose(p.half_phrases, song.downbeats[3::4], atol=0.01)


def test_no_phrases_when_too_few_bars():
    p = phrases_for(steady_song(6, 4))
    assert len(p.phrases) == 0 and len(p.half_phrases) == 0
    assert p.skipped


def test_8_bars_are_enough():
    song = steady_song(24, 4, intro_bars=0)
    flags = np.ones(24, bool)
    flags[8] = False  # stretches of 8 and 15 bars
    p = phrases_for(song, flags)
    assert p.skipped == []
    assert np.allclose(p.half_phrases[:2], song.downbeats[[0, 4]], atol=0.01)


def test_7_bars_are_too_few():
    song = steady_song(24, 4)
    flags = np.ones(24, bool)
    flags[7] = False  # stretches of 7 and 16 bars
    p = phrases_for(song, flags)
    assert p.skipped == [(song.downbeats[0], song.downbeats[7])]
    assert (p.half_phrases > song.downbeats[7]).all()


def test_stretches_are_scored_separately():
    # an unconfident bar splits the song; each side gets its own offset
    song = steady_song(41, 8)
    flags = np.ones(41, bool)
    flags[20] = False
    p = phrases_for(song, flags)
    assert np.allclose(p.phrases[:3], song.downbeats[[0, 8, 16]], atol=0.01)
    # the second stretch starts at bar 21; its sections start at bars 24, 32 and 40
    assert np.allclose(p.phrases[3:], song.downbeats[[24, 32, 40]], atol=0.01)
    assert np.allclose(
        p.half_phrases, song.downbeats[[0, 4, 8, 12, 16, 24, 28, 32, 36, 40]], atol=0.01
    )


def test_short_stretch_skipped_but_long_one_kept():
    song = steady_song(48, 8)
    flags = np.ones(48, bool)
    flags[5] = False  # a 5-bar stretch, then 42 bars
    p = phrases_for(song, flags)
    assert p.skipped == [(song.downbeats[0], song.downbeats[5])]
    assert np.allclose(p.phrases, song.downbeats[[8, 16, 24, 32, 40]], atol=0.01)


def test_bar_changes_peak_at_section_starts():
    song = steady_song(32, 8)
    changes = bar_changes(bar_features(song.signal, song.sr, song.downbeats))
    assert len(changes) == 31  # one per bar but the first
    for section in (8, 16, 24):  # a crash rings into the next bar, so it may peak there
        assert changes[section - 1 : section + 1].max() > 3 * np.median(changes)


def test_robust_z_uses_median_and_mad():
    z = robust_z(np.array([1.0, 2.0, 3.0, 4.0, 100.0]))
    assert z[2] == pytest.approx(0.0)
    assert z[1] == pytest.approx(-1 / (1.4826 * 1.0))
    assert z[4] > 60


def test_peaks_are_the_highest_within_two_bars():
    z = np.array([0.0, 1.0, 3.0, 2.0, 2.5, 0.5, -1.0, 4.0, 0.0, 0.0])
    # bar 4 (2.5) has a higher bar 2 within 2 bars, bar 3 is lower than bar 2
    assert find_peaks(z) == [2, 7]


def test_peaks_need_a_positive_z():
    assert find_peaks(np.array([-1.0, -0.5, -2.0, -0.1, -3.0])) == []


def blocks(steps, bars=32, seed=0):
    """Features that jump to a new random level at each step bar, flat in between"""
    rng = np.random.default_rng(seed)
    out = np.zeros((bars, 6))
    level = 10 + rng.normal(size=6)
    for b in range(bars):
        if b in steps:
            level = 10 + rng.normal(size=6)
        out[b] = level
    return out


def test_votes_fold_to_mod_4_and_phrases_take_the_stronger_position():
    # changes at 4, 12, 20, 28 (mod 8 = 4) and once at 8 (mod 8 = 0)
    placement = place_stretch(blocks({4, 8, 12, 20, 28}))
    assert placement.half_offset == 0
    assert placement.offset == 4


def test_phrases_follow_the_other_position_when_it_has_more_votes():
    placement = place_stretch(blocks({0 + 8, 16, 24, 20}))
    assert placement.half_offset == 0
    assert placement.offset == 0


def test_confidence_is_the_margin_between_the_best_two_folded_positions():
    # 4 equally strong changes on one position and 1 on another: (4 - 1) / 4
    placement = place_stretch(blocks({4, 12, 20, 28, 9}))
    assert placement.half_offset == 0
    assert 0.5 < placement.confidence < 1.0
    # a single position has no runner-up
    assert place_stretch(blocks({8, 16, 24})).confidence == pytest.approx(1.0)


def test_evenly_changing_bars_have_no_structure():
    angle = np.arange(40) * 0.3
    features = 10 + np.column_stack([np.cos(angle), np.sin(angle)])
    assert place_stretch(features) is None


@pytest.mark.parametrize("seed", range(8))
def test_sparse_noisy_sections_phrases_on_the_section_starts(seed):
    # sections change every 16 bars (some 8); fills and hat changes in between
    song = sparse_song(seed)
    p = phrases_for(song)
    assert np.allclose(p.phrases, song.downbeats[2::8], atol=0.01)
    assert np.isin(np.round(song.section_starts, 2), np.round(p.phrases, 2)).all()
    assert p.skipped == []


def test_mismatched_features_rejected():
    song = synth_song(bars=8)
    bars = Bars(song.downbeats, np.ones(8, bool), 4, [], 1.0)
    with pytest.raises(ValueError):
        find_phrases(bars, np.zeros((7, 3)))


def test_intro_longer_than_half_a_phrase():
    song = steady_song(54, 8, intro_bars=6)
    p = phrases_for(song)
    assert np.allclose(p.phrases, song.downbeats[6::8], atol=0.01)
    assert np.allclose(p.half_phrases, song.downbeats[2::4], atol=0.01)


def test_tiny_periodic_differences_are_not_structure():
    # near-identical bars but for a tiny change every 8 bars
    features = np.ones((48, 6)) + 1e-4 * np.random.default_rng(0).random((48, 6))
    features[:, 0] += 1e-3 * ((np.arange(48) // 8) % 2)
    assert place_stretch(features) is None


def test_identical_bars_are_skipped():
    p = phrases_for_features(np.full((24, 5), 3.0))
    assert len(p.phrases) == 0 and len(p.half_phrases) == 0 and p.skipped


def phrases_for_features(features):
    starts = np.arange(len(features)) * 2.0
    bars = Bars(starts, np.ones(len(starts), bool), 4, [], 1.0)
    return find_phrases(bars, features)
