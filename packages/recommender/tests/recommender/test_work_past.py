"""
Tests for basstler.recommender.work_past and basstler.recommender.spread: what is open
at a moment, how much of what began ended in time, and the middle of some numbers.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from basstler.recommender.spread import Spread
from basstler.recommender.work_past import Outcome, WorkEnd

from .work_past_builders import moment, past, piece

# %% a spread


@pytest.mark.parametrize(
    ("share", "expected"), [(0, 1), (0.25, 2), (0.5, 3), (0.75, 4), (1, 5)]
)
def test_a_share_of_the_values_is_no_larger_than_the_value_it_gives(share, expected):
    """
    The values are one to five, in another order.
    """
    assert Spread(values=(5, 3, 1, 4, 2)).value_at(share=share) == expected


def test_the_middle_of_an_even_count_is_a_value_that_occurred():
    """
    No average of the two middle values is made up.
    """
    assert Spread(values=(10, 1, 7, 2)).middle == 2


# %% what is open


def test_a_piece_is_half_finished_from_its_start_to_its_end():
    """
    One that never began and one set aside are not.
    """
    work = past(
        piece(name="ended", started=1, ended=5),
        piece(name="open", started=2),
        piece(name="idea"),
        piece(name="deferred", started=2, is_set_aside=True),
    )
    assert [
        len(work.half_finished_at(moment=moment(day))) for day in (0, 1, 2, 5, 100)
    ] == [0, 1, 2, 1, 1]


def test_only_pieces_old_enough_say_how_many_end_in_time():
    """
    One ended in time, one too late, one was given up in time and one is too young.
    """
    work = past(
        piece(name="in-time", started=0, ended=20),
        piece(name="late", started=0, ended=40),
        piece(name="given-up", started=0, ended=3, end=WorkEnd.LEFT),
        piece(name="young", started=90),
    )
    assert work.outcome_within(limit=timedelta(days=30)) == Outcome(
        case_count=3, finished_count=1, left_count=1
    )


# %% going quiet


def test_a_piece_goes_quiet_on_its_last_day_of_work_before_a_long_pause():
    """
    It was worked on again on no day after the tenth.
    """
    quiet = piece(started=3, last_changed=10)
    assert quiet.went_quiet_on(pause=timedelta(days=21), looked_at=moment(100)) == (
        moment(10).date()
    )


@pytest.mark.parametrize(
    "busy",
    [
        piece(started=3, last_changed=90),
        piece(started=3, last_changed=10, ended=12),
        piece(),
    ],
    ids=["changed-lately", "ended-soon-after", "never-began"],
)
def test_a_piece_without_a_long_pause_did_not_go_quiet(busy):
    """
    Each was touched or ended before the pause was long enough.
    """
    assert busy.went_quiet_on(pause=timedelta(days=21), looked_at=moment(100)) is None
