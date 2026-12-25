"""
Tests for basstler.recommender.finishing_habits: what the past shows of starting work
and of bringing it to an end.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from basstler.recommender.finishing_habits import (
    HalfFinishedWork,
    IdeasThatWait,
    LimitOnNewWork,
    StartsAroundQuiet,
    StopsInTheFirstDays,
)
from basstler.recommender.work_findings import FindingBasis
from basstler.recommender.work_past import Outcome, PlannedPiece, WorkPast

from .work_past_builders import past, piece

# %% started and not finished


def test_half_finished_work_is_counted_on_the_first_of_each_month():
    """
    The invented past begins on 7 January and is looked at on 18 March.
    """
    habit = HalfFinishedWork(
        past=past(
            piece(name="done", written=0, started=1, ended=30),
            piece(name="open", written=0, started=2),
            piece(name="late", written=0, started=40),
            looked=70,
        )
    )
    assert habit.open_count_by_day == {
        date(2030, 2, 1): 2,
        date(2030, 3, 1): 2,
        date(2030, 3, 18): 2,
    }
    assert not habit.grew_most_months


def test_what_is_open_at_the_first_limit_is_followed_to_the_second():
    """
    The quick piece had ended by the first limit, the young one is not old enough.
    """
    habit = HalfFinishedWork(
        past=past(
            piece(name="quick", written=0, started=1, ended=5),
            piece(name="slow", written=0, started=1, ended=41),
            piece(name="open", written=0, started=1),
            piece(name="young", written=0, started=80),
        )
    )
    assert habit.outcome_of_the_rest == Outcome(
        case_count=2, finished_count=1, left_count=0
    )


def test_open_work_nobody_touched_lately_is_told_apart():
    """
    The other piece was worked on five days before the look.
    """
    habit = HalfFinishedWork(
        past=past(
            piece(name="still", written=0, started=1),
            piece(name="moving", written=0, started=1, last_changed=95),
        )
    )
    assert habit.untouched_count == 1


@pytest.mark.parametrize(
    ("open_count", "basis"), [(19, FindingBasis.OBSERVED), (20, FindingBasis.MEASURED)]
)
def test_few_cases_are_only_observed(open_count: int, basis: FindingBasis):
    """
    Twenty cases are the least that count as measured.
    """
    pieces = (
        piece(name=f"open-{number}", written=0, started=1)
        for number in range(open_count)
    )
    assert HalfFinishedWork(past=past(*pieces)).finding().basis is basis


def test_without_half_finished_work_there_is_nothing_to_tell():
    """
    The only piece was finished.
    """
    work = past(piece(written=0, started=1, ended=2))
    assert HalfFinishedWork(past=work).finding() is None


# %% where work stops


def quiet_piece(*, number: int, days_worked: int) -> PlannedPiece:
    """
    :param number: Its place among the pieces, which start a day apart.
    :param days_worked: How many days after its start it was last touched.
    :return: A piece nobody finished.
    """
    start = 20 + number
    return piece(
        name=f"quiet-{number}",
        plan=f"plan-{number}",
        written=0,
        started=start,
        last_changed=start + days_worked,
    )


@pytest.mark.parametrize(
    ("days_worked", "is_found"),
    [
        pytest.param((0, 3, 1, 9, 0, 2), True, id="early in both halves"),
        pytest.param((0, 1, 2, 9, 9, 9), False, id="early in one half only"),
    ],
)
def test_work_has_to_stop_early_in_both_halves(
    days_worked: tuple[int, ...], is_found: bool
):
    """
    Four of the six cases are early where it holds, three where it does not.
    """
    habit = StopsInTheFirstDays(
        past=past(
            *(
                quiet_piece(number=number, days_worked=days)
                for number, days in enumerate(days_worked)
            )
        )
    )
    assert len(habit.quiet_pieces) == len(days_worked)
    assert (habit.finding() is not None) is is_found


def test_a_piece_started_too_lately_to_be_quiet_is_no_case():
    """
    It began ten days before the look.
    """
    habit = StopsInTheFirstDays(past=past(piece(written=0, started=90)))
    assert (habit.known_pieces, habit.quiet_pieces) == ((), ())


def test_starts_before_the_quiet_are_compared_with_the_same_days_around():
    """
    Work went quiet on day 40: one other piece began on day 39 and one on day 26, and a
    piece of the same plan does not count.
    """
    habit = StopsInTheFirstDays(
        past=past(
            piece(name="quiet", plan="old", written=0, started=40),
            piece(name="same", plan="old", written=0, started=39, ended=39.5),
            piece(name="near", plan="new", written=0, started=39, ended=39.5),
            piece(name="usual", plan="other", written=0, started=26, ended=26.5),
        )
    )
    assert habit.starts_around_quiet == StartsAroundQuiet(near_count=1, usual_count=0.5)
    assert habit.is_pushed_aside


# %% a limit on new work


@pytest.fixture
def stuck_past() -> WorkPast:
    """
    :return: Two pieces that never end, and later ones each done in a day.
    """
    return past(
        piece(name="stuck", written=0, started=0),
        piece(name="stuck too", written=0, started=0),
        *(
            piece(name=f"quick-{number}", written=1, started=number, ended=number + 1)
            for number in range(2, 12)
        ),
    )


def test_a_limit_is_told_when_only_ending_stuck_work_makes_room(stuck_past: WorkPast):
    """
    The two stuck pieces take both places the rules allow.
    """
    habit = LimitOnNewWork(past=stuck_past, most_open=2)
    assert [replayed.finished_count for replayed in habit.without_verdicts] == [
        0,
        0,
        10,
    ]
    assert [replayed.finished_count for replayed in habit.with_verdicts] == [10, 10, 10]
    assert habit.finding() is not None


def test_a_limit_that_costs_nothing_is_no_finding():
    """
    The second piece began after the first had ended.
    """
    work = past(
        piece(name="first", written=0, started=0, ended=1),
        piece(name="second", written=0, started=2, ended=3),
    )
    assert LimitOnNewWork(past=work).finding() is None


def test_the_weeks_that_gather_more_than_they_end_are_counted():
    """
    The first week holds the start of the record and is no full one.
    """
    habit = LimitOnNewWork(
        past=past(
            piece(name="old", written=0, started=1, ended=8),
            piece(name="one", written=8),
            piece(name="two", written=9),
            piece(name="done", written=1, started=2, ended=15),
            looked=22,
        )
    )
    assert len(habit.full_weeks) == 2
    assert habit.growing_week_count == 1


# %% ideas nobody started


def test_only_what_waited_long_enough_to_know_is_an_idea():
    """
    One of the two that waited was started later.
    """
    habit = IdeasThatWait(
        past=past(
            piece(name="soon", written=0, started=3),
            piece(name="late", written=0, started=20),
            piece(name="never", written=0),
            piece(name="set aside", written=0, is_set_aside=True),
            piece(name="young", written=90),
        )
    )
    names = [waiting.reference.item_identifier for waiting in habit.waiting_pieces]
    assert (names, habit.late_start_count) == (["late", "never"], 1)
    assert habit.finding() is None


def test_ideas_that_are_seldom_started_are_told():
    """
    None of twenty was ever started.
    """
    ideas = (piece(name=f"idea-{number}", written=0) for number in range(20))
    habit = IdeasThatWait(past=past(*ideas), later=timedelta(days=30))
    assert habit.finding().basis is FindingBasis.MEASURED
