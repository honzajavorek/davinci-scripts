import numpy as np

from davinci_scripts.beats.halftime import fill_half_time


def test_double_gap_gets_midpoint_beat():
    beats = np.array([0.0, 0.5, 1.0, 2.0, 2.5, 3.0, 3.5])
    filled, _, _ = fill_half_time(beats, np.array([0.0, 2.0]))
    assert filled.tolist() == [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5]


def test_gaps_outside_the_range_are_untouched():
    for ratio in (1.7, 2.4):
        beats = np.array([0.0, 0.5, 1.0, 1.5, 1.5 + 0.5 * ratio, 2.0 + 0.5 * ratio])
        filled, _, inserted = fill_half_time(beats, np.array([0.0]))
        assert filled.tolist() == beats.tolist()
        assert not inserted.any()


def test_bar_with_twice_the_beats_gets_a_downbeat_in_the_middle():
    beats = np.arange(24) * 0.5
    downbeats = np.array([0.0, 2.0, 6.0, 8.0, 10.0])  # the third bar holds 8 beats
    filled, new_downbeats, inserted = fill_half_time(beats, downbeats)
    assert filled.tolist() == beats.tolist()
    assert new_downbeats.tolist() == [0.0, 2.0, 4.0, 6.0, 8.0, 10.0]
    assert inserted.tolist() == [False, False, True, False, False, False]


def test_filling_a_gap_can_make_a_double_bar():
    # beats every 1.0 s from 2.0 to 6.0 (half tempo) between steady 0.5 s beats
    beats = np.array(
        [0.0, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0, 6.5, 7.0, 7.5, 8.0, 8.5]
    )
    downbeats = np.array([0.0, 2.0, 6.0, 8.0])
    filled, new_downbeats, inserted = fill_half_time(beats, downbeats)
    assert len(filled) == 4 + 8 + 4 + 2  # the quarter-bar gaps are filled
    assert new_downbeats.tolist() == [0.0, 2.0, 4.0, 6.0, 8.0]
    assert inserted.tolist() == [False, False, True, False, False]


def test_nothing_to_fill_is_unchanged():
    beats = np.arange(16) * 0.5
    downbeats = np.array([0.0, 2.0, 4.0, 6.0])
    filled, new_downbeats, inserted = fill_half_time(beats, downbeats)
    assert filled.tolist() == beats.tolist()
    assert new_downbeats.tolist() == downbeats.tolist()
    assert not inserted.any()


def test_no_beats_or_downbeats_is_unchanged():
    filled, new_downbeats, inserted = fill_half_time(np.array([]), np.array([]))
    assert len(filled) == len(new_downbeats) == len(inserted) == 0
    filled, new_downbeats, inserted = fill_half_time(
        np.array([0.0, 0.5, 1.0]), np.array([0.0])
    )
    assert len(filled) == 3 and not inserted.any()


def test_gap_boundaries_are_filled():
    for ratio in (1.75, 2.3):
        beats = np.array([0.0, 1.0, 2.0, 3.0, 3.0 + ratio, 4.0 + ratio])
        filled, _, _ = fill_half_time(beats, np.array([0.0]))
        assert len(filled) == len(beats) + 1, ratio


def test_bar_with_three_times_the_beats_is_not_split():
    beats = np.arange(20) * 0.5
    downbeats = np.array([0.0, 2.0, 4.0, 10.0])  # the third bar holds 12 beats
    _, new_downbeats, inserted = fill_half_time(beats, downbeats)
    assert new_downbeats.tolist() == downbeats.tolist()
    assert not inserted.any()


def test_doubled_last_bar_is_split():
    beats = np.arange(20) * 0.5  # bars of 4 beats, then a last bar of 8
    downbeats = np.array([0.0, 2.0, 4.0, 6.0])
    _, new_downbeats, inserted = fill_half_time(beats, downbeats)
    assert new_downbeats.tolist() == [0.0, 2.0, 4.0, 6.0, 8.0]
    assert inserted.tolist() == [False, False, False, False, True]


def test_tie_for_the_usual_count_goes_to_the_smaller():
    beats = np.arange(12) * 0.5
    downbeats = np.array([0.0, 1.0, 3.0, 5.0])  # beats per bar: 2, 4, 4, 2
    _, new_downbeats, inserted = fill_half_time(beats, downbeats)
    assert new_downbeats.tolist() == [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    assert inserted.tolist() == [False, False, True, False, True, False]
