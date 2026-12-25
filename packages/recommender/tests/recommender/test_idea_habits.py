"""
Tests for basstler.recommender.idea_habits: whether more new things than usual begin on
the days a piece of work goes quiet.
"""

from __future__ import annotations

import pytest

from basstler.recommender.idea_habits import (
    ComparedDays,
    DayComparison,
    NewIdeasAroundQuiet,
)
from basstler.recommender.work_findings import FindingConfidence
from basstler.recommender.work_past import OpenedWork, PlannedPiece, WorkPast

from .work_past_builders import ROBOT, moment, past, piece


def quiet_piece(*, number: int = 0, days: tuple[float, ...]) -> PlannedPiece:
    """
    :param number: What tells it from the others.
    :param days: The days it was worked on, the last one long before the look.
    :return: A piece of a plan of its own.
    """
    return piece(name=f"quiet-{number}", plan="old", started=days[0], days=days)


def idea(*, plan: str, written: float) -> PlannedPiece:
    """
    :param plan: Its plan.
    :param written: The day it was written down.
    :return: A piece nobody began.
    """
    return piece(name=f"idea-{written}", plan=plan, written=written)


# %% the days compared


def test_new_things_elsewhere_are_counted_the_day_before_to_the_day_after():
    """
    The piece went quiet on day 40, after ordinary days 30 and 34.

    Around day 40 a plan was written into, one saw work begin and an issue was opened.
    """
    habit = NewIdeasAroundQuiet(
        past=past(
            quiet_piece(days=(30, 34, 40)),
            idea(plan="near", written=39),
            idea(plan="near", written=41),
            idea(plan="old", written=40),
            idea(plan="too early", written=38),
            idea(plan="ordinary", written=34),
            piece(name="begun", plan="begun", written=1, started=40, ended=41),
            piece(
                name="begun long ago",
                plan="begun long ago",
                started=40,
                ended=41,
                is_start_known=False,
            ),
            opened_works=(
                OpenedWork(repository=ROBOT, number=1, opened_at=moment(41)),
                OpenedWork(repository=ROBOT, number=2, opened_at=moment(41)),
            ),
        )
    )
    assert habit.against_own_days.comparisons == (
        DayComparison(day=moment(40).date(), quiet_count=3, ordinary_count=0.5),
    )


def test_the_first_day_of_the_record_shows_nothing_new():
    """
    Everything written down when the record begins may be old, and nobody saw the day
    before.
    """
    habit = NewIdeasAroundQuiet(
        past=past(
            quiet_piece(number=1, days=(0,)),
            quiet_piece(number=2, days=(2, 6)),
            piece(name="old", plan="older", written=6, is_from_before_record=True),
        )
    )
    assert habit.against_own_days.comparisons == (
        DayComparison(day=moment(6).date(), quiet_count=0, ordinary_count=0),
    )
    assert [quiet.last_day for quiet in habit.quiet_pieces] == [moment(6).date()]


def test_the_same_weekday_is_compared_where_anything_was_worked_on():
    """
    Of the same weekday around day 40, only on day 33 and day 54 anybody worked.
    """
    habit = NewIdeasAroundQuiet(
        past=past(
            quiet_piece(days=(40,)),
            piece(name="busy", plan="busy", written=1, days=(33, 50, 54), started=33),
            idea(plan="near", written=40),
            idea(plan="weeks later", written=54),
            looked=70,
        )
    )
    assert habit.against_own_days.comparisons == ()
    assert habit.against_same_weekday.comparisons == (
        DayComparison(day=moment(40).date(), quiet_count=1, ordinary_count=1),
    )


@pytest.mark.parametrize(
    ("extra_counts", "chance"),
    [((1, 1, 1), 1 / 8), ((9, 1, 1), 1 / 8), ((2, 1, -1), 3 / 8), ((0, 0, 0), 1)],
)
def test_the_chance_is_how_many_sign_flips_give_as_many(
    extra_counts: tuple[int, ...], chance: float
):
    """
    Each day is as likely to have had more as to have had less.

    Three days have eight ways, and one day with many counts no more than the others.
    """
    days = ComparedDays(
        comparisons=tuple(
            DayComparison(
                day=moment(number).date(), quiet_count=10 + extra, ordinary_count=10
            )
            for number, extra in enumerate(extra_counts)
        )
    )
    assert days.chance_of_as_many == pytest.approx(chance, abs=0.02)


# %% what is told


def past_with_ideas(*, idea_days: tuple[float, ...], case_count: int) -> WorkPast:
    """
    :param idea_days: The days after the start of each piece something new is written.
    :param case_count: How many pieces go quiet, each on its fourth day.
    :return: Pieces begun five days apart, with one ordinary day each.
    """
    starts = [20 + 5 * number for number in range(case_count)]
    return past(
        *(
            quiet_piece(number=number, days=(start, start + 3))
            for number, start in enumerate(starts)
        ),
        *(
            idea(plan=f"new-{start}-{day}", written=start + day)
            for start in starts
            for day in idea_days
        ),
        looked=400,
    )


def test_more_new_things_around_the_quiet_are_told_without_a_proof():
    """
    Ideas came on the last day alone, twelve times out of twelve.
    """
    work = past_with_ideas(idea_days=(3,), case_count=12)
    finding = NewIdeasAroundQuiet(past=work).finding()
    assert finding.confidence is FindingConfidence.LOW
    assert finding.text == (
        "On the days around a piece going quiet, new things appeared in about 1 other "
        "plans or repositories, against 0 on that piece's ordinary days. This fits "
        "what you describe, but it is no proof."
    )


@pytest.mark.parametrize(("idea_days", "is_said"), [((3,), False), ((-4, 3, 10), True)])
def test_a_weekday_that_shows_nothing_is_said(
    idea_days: tuple[int, ...], is_said: bool
):
    """
    Somebody worked a week before and after each last day, and in one case as many new
    things came then.
    """
    starts = [20 + 70 * number for number in range(12)]
    weeks_around = tuple(start + days for start in starts for days in (-4, 10))
    work = past(
        *(
            quiet_piece(number=number, days=(start, start + 3))
            for number, start in enumerate(starts)
        ),
        *(
            idea(plan=f"new-{start}-{day}", written=start + day)
            for start in starts
            for day in idea_days
        ),
        piece(name="busy", plan="old", started=weeks_around[0], days=weeks_around),
        looked=900,
    )
    finding = NewIdeasAroundQuiet(past=work).finding()
    assert ("chance alone can give" in finding.evidence) is is_said


@pytest.mark.parametrize(
    ("idea_days", "case_count"),
    [
        pytest.param((0, 3), 12, id="as many as usual"),
        pytest.param((3,), 5, id="too few days"),
        pytest.param((), 12, id="nothing new at all"),
    ],
)
def test_what_may_be_chance_is_not_told(idea_days: tuple[float, ...], case_count: int):
    """
    Five days that all point the same way still come by chance once in 32 times.
    """
    work = past_with_ideas(idea_days=idea_days, case_count=case_count)
    assert NewIdeasAroundQuiet(past=work).finding() is None


def test_without_quiet_work_there_is_nothing_to_compare():
    """
    The one piece never began.
    """
    work = past(idea(plan="new", written=3))
    assert NewIdeasAroundQuiet(past=work).finding() is None
