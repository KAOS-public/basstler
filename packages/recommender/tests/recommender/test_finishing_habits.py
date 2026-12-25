"""
Tests for basstler.recommender.finishing_habits: what the past shows of starting work
and of bringing it to an end.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

import pytest

from basstler.github.issue import DatedIssue
from basstler.recommender.finishing_habits import (
    HalfFinishedWork,
    IdeasThatWait,
    StopsInTheFirstDays,
)
from basstler.recommender.page_documents import LinkKind, PageLink
from basstler.recommender.work_findings import FindingBasis
from basstler.recommender.work_past import Outcome, PlannedPiece, WorkEnd

from .work_past_builders import moment, open_pull_request, past, piece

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


def test_the_same_pieces_are_followed_through_every_limit():
    """
    The look is on day 100, so a piece begun on day 40 is old enough for the first two
    limits alone, and is left out of all three.
    """
    habit = HalfFinishedWork(
        past=past(
            piece(name="quick", started=1, ended=5),
            piece(name="given up", started=1, ended=6, end=WorkEnd.LEFT),
            piece(name="slow", started=1, ended=41),
            piece(name="slower", started=1, ended=81),
            piece(name="open", started=1),
            piece(name="young", started=40, ended=41),
            piece(name="unseen", started=1, ended=5, is_start_known=False),
            piece(name="unseen lately", started=80, is_start_known=False),
            piece(name="handed over", started=1, is_set_aside=True),
            piece(name="also handed over", started=2, is_set_aside=True),
            piece(name="handed over lately", started=80, is_set_aside=True),
        )
    )
    assert [outcome.finished_count for outcome in habit.outcomes.values()] == [1, 2, 3]
    assert {outcome.case_count for outcome in habit.outcomes.values()} == {5}
    assert habit.outcome_of_the_rest == Outcome(
        case_count=3, finished_count=1, left_count=0
    )
    evidence = habit.finding().evidence
    assert (
        "Of 5 pieces begun at least 90 days ago, 1 was finished within 30 days, 2 "
        "within 60 and 3 within 90." in evidence
    )
    assert "Of 3 still open after 30 days, 1 was finished in the 30 days" in evidence
    assert "Left out: 1 whose start nobody saw, 2 put off or handed over" in evidence


def test_too_young_a_past_says_no_share():
    """
    The one piece began ten days before the look.
    """
    habit = HalfFinishedWork(past=past(piece(started=90)))
    assert "No piece is old enough" in habit.finding().evidence


def test_open_work_nobody_touched_lately_is_told_apart():
    """
    The look is on day 100, and 21 days have to pass; on GitHub something happened to
    one of the pieces since.
    """
    habit = HalfFinishedWork(
        past=past(
            piece(name="still", started=1),
            piece(
                name="talked about",
                started=1,
                last_changed=79,
                pull_request=open_pull_request(updated=80),
            ),
            piece(
                name="quiet",
                started=1,
                pull_request=open_pull_request(number=2, updated=79),
            ),
            piece(name="three weeks not over", started=1, last_changed=80),
            piece(name="moving", started=1, last_changed=95),
        )
    )
    assert habit.untouched_count == 3
    assert (
        "3 of the 5 were not touched for 21 days; on GitHub something happened to 1 of "
        "them since." in habit.finding().evidence
    )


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


def test_the_topic_most_open_work_belongs_to_is_named():
    """
    A plan named like another one with more words after it is of the same topic, which
    the longer word ``sheds`` is not.
    """
    plan_ids = ("shed", "shed-roof", "shed-roof-tiles", "sheds", "garden")
    habit = HalfFinishedWork(
        past=past(
            *(
                piece(
                    name=plan_id,
                    plan=plan_id,
                    started=1,
                    pull_request=(
                        None
                        if plan_id == "garden"
                        else open_pull_request(number=number, is_draft=number > 1)
                    ),
                )
                for number, plan_id in enumerate(plan_ids)
            )
        )
    )
    assert (habit.largest_topic.plan_id, habit.largest_topic.piece_count) == ("shed", 3)
    assert habit.finding().text == (
        "About 5 pieces are started and not finished, in 5 plans; 3 of them are parts "
        "of one tool, shed. 4 have an open pull request: 2 are marked ready, 2 are "
        "still drafts."
    )


READY = open_pull_request(number=1)
"""
A pull request ready to merge.
"""

DRAFT = open_pull_request(number=2, is_draft=True)
"""
One that is not.
"""


@pytest.mark.parametrize(
    ("pull_requests", "sentence", "advice"),
    [
        pytest.param(
            (None,), "", "This week, end one open piece: finish it,", id="none"
        ),
        pytest.param(
            (DRAFT,),
            " 1 has an open pull request: 1 is still a draft.",
            "This week, end one open piece: finish it,",
            id="drafts-only",
        ),
        pytest.param(
            (DRAFT, READY),
            " 2 have an open pull request: 1 is marked ready, 1 is still a draft.",
            "End the one that is ready: merge it,",
            id="one-ready",
        ),
        pytest.param(
            (READY, open_pull_request(number=3)),
            " 2 have an open pull request: 2 are marked ready.",
            "End one of the 2 ready ones: merge it,",
            id="two-ready",
        ),
    ],
)
def test_only_what_is_marked_ready_is_advised_to_be_merged(
    pull_requests: tuple[DatedIssue | None, ...], sentence: str, advice: str
):
    """
    A draft waits for more than its last step.
    """
    finding = HalfFinishedWork(
        past=past(
            *(
                piece(name=f"open-{number}", started=1, pull_request=pull_request)
                for number, pull_request in enumerate(pull_requests)
            )
        )
    ).finding()
    assert finding.text.endswith(f"finished, in 1 plan.{sentence}")
    assert finding.try_this == (
        f"{advice} or close it with a sentence on what you learned."
    )


def test_the_ready_pull_requests_are_linked_with_how_they_stand():
    """
    Two pieces share the ready one, which is linked once; the draft and the closed one
    are not.
    """
    closed = replace(open_pull_request(number=4), closed_at=moment(3))
    work = past(
        *(
            piece(name=f"open-{number}", started=1, pull_request=pull_request)
            for number, pull_request in enumerate((READY, READY, DRAFT, closed))
        )
    )
    assert HalfFinishedWork(past=work).finding().links == (
        PageLink(
            kind=LinkKind.PULL_REQUEST,
            title=READY.title,
            url=READY.url,
            state="open, marked ready",
            read_at=work.looked_at,
        ),
    )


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


def finished_piece(*, number: int, days_worked: int) -> PlannedPiece:
    """
    :param number: Its place among the pieces, which start a day apart.
    :param days_worked: How many days after its start it was last touched.
    :return: A piece that was finished on its last day.
    """
    start = 20 + number
    return piece(
        name=f"finished-{number}",
        started=start,
        last_changed=start + days_worked,
        ended=start + days_worked,
    )


@pytest.mark.parametrize(
    ("finished_days_worked", "is_found"),
    [
        pytest.param((0, 9, 9, 9), True, id="finished work goes on longer"),
        pytest.param((0, 1, 9, 9), True, id="fewer finished ones stop early"),
        pytest.param((0, 1, 2, 9), False, id="finished work is as short"),
        pytest.param((), False, id="nothing to compare with"),
    ],
)
def test_work_that_stops_is_compared_with_work_that_was_finished(
    finished_days_worked: tuple[int, ...], is_found: bool
):
    """
    Three of the four quiet pieces were last touched in their first three days.
    """
    habit = StopsInTheFirstDays(
        past=past(
            *(
                quiet_piece(number=number, days_worked=days)
                for number, days in enumerate((0, 3, 1, 9))
            ),
            *(
                finished_piece(number=number, days_worked=days)
                for number, days in enumerate(finished_days_worked)
            ),
        )
    )
    assert len(habit.quiet_pieces) == 4
    assert len(habit.finished_pieces) == len(finished_days_worked)
    assert (habit.finding() is not None) is is_found


def test_a_piece_that_was_given_up_is_no_finished_one():
    """
    Neither one went quiet.
    """
    habit = StopsInTheFirstDays(
        past=past(
            piece(name="finished", started=1, ended=2),
            piece(name="given up", started=1, ended=2, end=WorkEnd.LEFT),
        )
    )
    assert [
        finished.reference.item_identifier for finished in habit.finished_pieces
    ] == ["finished"]


def test_a_piece_started_too_lately_to_be_quiet_is_no_case():
    """
    It began ten days before the look.
    """
    habit = StopsInTheFirstDays(past=past(piece(written=0, started=90)))
    assert (habit.known_pieces, habit.quiet_pieces) == ((), ())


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
            piece(name="done soon", written=0, ended=10),
            piece(name="old", written=0, is_from_before_record=True),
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


@pytest.mark.parametrize(
    ("dependent_count", "sentence"),
    [
        (0, "."),
        (
            4,
            ": 0% of those that wait for nothing, 50% of those that wait for another "
            "piece.",
        ),
        (20, "."),
    ],
)
def test_ideas_that_depend_on_other_work_are_told(dependent_count: int, sentence: str):
    """
    Two of twenty began in the thirty days after the first two weeks.
    """
    habit = IdeasThatWait(
        past=past(
            *(
                piece(
                    name=f"idea-{number}",
                    started=20 if number < 2 else None,
                    depends_on_another=number < dependent_count,
                )
                for number in range(20)
            )
        )
    )
    assert habit.finding().text == (
        "Of 20 pieces not started within 2 weeks, 2 began in the next 30 days"
        f"{sentence}"
    )
