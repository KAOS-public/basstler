"""
Tests for basstler.recommender.counted_work and what it is made from: which work fills
the shares of a week.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.finish_pace import FinishedWork
from basstler.recommender.goal_outlook import GoalReview
from basstler.recommender.noted_work import CountOrigin, NotedLength, WorkNotes
from basstler.recommender.owner_identity import MergeCredit
from basstler.recommender.owner_settings import (
    OwnerSettings,
    ShareCounts,
    ShareCountsSetting,
)
from basstler.recommender.phd_problem import FinishedParts
from basstler.recommender.priority_policy import PriorityPolicy, SizeBucket
from basstler.recommender.private_inputs import WorkDone, WorkLog
from basstler.recommender.weekly_ledger import WeeklyRhythm
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile

KNOWLEDGE = OwnerKnowledge.read_from(folder=DailyListDataset.COUNTED_INPUTS.value)
"""
A week of finished, noted and reviewed work.
"""

POLICY = PriorityPolicy.from_yaml(
    text=TextFile(path=PriorityPolicyFile.MORNING.value).read()
)
"""
The policy whose thesis is the PhD.
"""

MONDAY = date(2030, 1, 21)
"""
The first day of the week.
"""

THURSDAY = date(2030, 1, 24)
"""
The day it is looked at.
"""


def review(
    *, knowledge: OwnerKnowledge = KNOWLEDGE, policy: PriorityPolicy = POLICY
) -> GoalReview:
    """
    :param knowledge: What the owner knows.
    :param policy: The policy.
    :return: The week as it stands on :data:`THURSDAY`.
    """
    return GoalReview.from_assessed(
        knowledge=knowledge,
        tasks=(),
        policy=policy,
        day=THURSDAY,
        rhythm=WeeklyRhythm(),
    )


def points_of(
    *, origin: CountOrigin, reviewed: GoalReview, counts: ShareCounts
) -> dict[date, tuple[str, float]]:
    """
    :param origin: What says that work counts.
    :param reviewed: A week.
    :param counts: A way to count.
    :return: The area and the points of such work by its day.
    """
    return {
        piece.done.day: (piece.done.focus_area_name, piece.done.points)
        for piece in reviewed.counted.pieces_by(counts=counts)
        if piece.origin is origin
    }


def finished(*, knowledge: OwnerKnowledge = KNOWLEDGE) -> FinishedWork:
    """
    :param knowledge: What the owner knows.
    :return: What is finished by it.
    """
    return review(knowledge=knowledge).finished


# %% what each way counts


def test_the_owners_time_is_what_they_did_themselves():
    """
    Tooling holds the log, two notes and a review; the thesis a note and a paper day.
    """
    points = review().counted.points_by_area(
        counts=ShareCounts.MY_TIME, first_day=MONDAY, last_day=THURSDAY
    )

    assert points == {"tooling": 2 + 1.5 + 6 + 1, "thesis": 6 + 6}


def test_landed_work_is_every_merged_pull_request_once_also_of_no_plan():
    """
    Two items share #5, #6 is of no plan, and #9 served the thesis; what only a plan
    says is finished is no merged pull request.
    """
    points = review().counted.points_by_area(
        counts=ShareCounts.LANDED_WORK, first_day=MONDAY, last_day=THURSDAY
    )

    assert points == {"tooling": 4 + 2, "thesis": 1}


@pytest.mark.parametrize("counts", list(ShareCounts))
def test_the_shares_are_made_of_what_the_owner_chose(counts: ShareCounts):
    """
    The recommended way holds until they choose.
    """
    knowledge = replace(
        KNOWLEDGE, settings=OwnerSettings(settings=(ShareCountsSetting(value=counts),))
    )
    chosen = review(knowledge=knowledge)

    assert chosen.ledger.points_by_area(
        first_day=MONDAY, last_day=THURSDAY
    ) == chosen.counted.points_by_area(
        counts=counts, first_day=MONDAY, last_day=THURSDAY
    )


def test_the_owners_time_counts_until_they_choose():
    """
    Nobody chose anything yet.
    """
    assert review().counted.counts is ShareCounts.MY_TIME


# %% notes, papers and reviews


def test_a_day_on_a_paper_is_half_a_day_and_never_added_to_a_note_of_that_day():
    """
    Two papers on Tuesday count once, and Wednesday was noted.
    """
    assert points_of(
        origin=CountOrigin.PAPER, reviewed=review(), counts=ShareCounts.MY_TIME
    ) == {date(2030, 1, 22): ("thesis", NotedLength.HALF_DAY.points)}


def test_a_note_for_none_of_the_areas_counts_for_no_share():
    """
    The bicycle is repaired on Thursday, when an hour of tooling was noted too.
    """
    assert points_of(
        origin=CountOrigin.NOTED, reviewed=review(), counts=ShareCounts.MY_TIME
    ) == {
        date(2030, 1, 23): ("thesis", NotedLength.HALF_DAY.points),
        THURSDAY: ("tooling", NotedLength.HOUR.points),
        MONDAY: ("tooling", NotedLength.HALF_DAY.points),
    }


@pytest.mark.parametrize(("points", "counted"), [(12, 3), (3, 1)])
def test_a_review_counts_a_quarter_of_the_change_and_at_least_one(
    points: int, counted: float
):
    """
    The change is of the largest size.
    """
    small, middle, _ = POLICY.size_buckets
    policy = replace(
        POLICY, size_buckets=(small, middle, SizeBucket(name="L", points=points))
    )

    assert points_of(
        origin=CountOrigin.REVIEW,
        reviewed=review(policy=policy),
        counts=ShareCounts.MY_TIME,
    ) == {MONDAY: ("tooling", counted)}


@pytest.mark.parametrize(
    ("day_done", "is_counted"),
    [(date(2030, 1, 22), False), (date(2030, 1, 29), True)],
    ids=("the same week", "the week after"),
)
def test_a_review_said_to_be_done_on_the_page_counts_once(
    day_done: date, is_counted: bool
):
    """
    The page's answer and the review on GitHub are one piece of work.
    """
    [sent] = KNOWLEDGE.observations.sent_reviews
    done = WorkDone(
        focus_area_name="tooling",
        day=day_done,
        points=1,
        work=sent.work or sent.pull_request,
    )
    knowledge = replace(KNOWLEDGE, work_log=WorkLog(work_done=(done,)))

    assert (
        bool(
            points_of(
                origin=CountOrigin.REVIEW,
                reviewed=review(knowledge=knowledge),
                counts=ShareCounts.MY_TIME,
            )
        )
        is is_counted
    )


def test_work_said_to_be_done_on_two_days_counts_on_the_first():
    """
    Pressing the button again finishes nothing more; work nobody named counts each time.
    """
    [sent] = KNOWLEDGE.observations.sent_reviews
    named, unnamed = (
        tuple(
            WorkDone(focus_area_name="tooling", day=day, points=2, work=work)
            for day in (THURSDAY, MONDAY)
        )
        for work in (sent.pull_request, None)
    )
    counted = review(
        knowledge=replace(KNOWLEDGE, work_log=WorkLog(work_done=(*named, *unnamed)))
    ).counted

    assert [
        piece.done for piece in counted.own_time if piece.origin is CountOrigin.LOGGED
    ] == [named[1], *unnamed]


# %% finished work


def test_a_merge_of_somebody_else_is_left_out_and_named():
    """
    #7 is of a plan, #8 of none.
    """
    assert "Draw new icons" not in [piece.title for piece in finished().pieces]
    assert [
        finished().merge_count_since(
            credit=MergeCredit.SOMEBODY_ELSE, first_day=first_day
        )
        for first_day in (MONDAY, THURSDAY)
    ] == [2, 0]


def test_a_merge_only_an_assistant_wrote_counts_and_is_named():
    """
    The page can then say how much of the week rests on such merges.
    """
    [merged] = [
        work
        for work in KNOWLEDGE.observations.works
        if work.pull_request is not None
        and work.pull_request.merge_credit is MergeCredit.SOMEBODY_ELSE
    ]
    credited = replace(
        merged,
        pull_request=replace(
            merged.pull_request, merge_credit=MergeCredit.SESSION_COMMITS
        ),
    )
    works = tuple(
        credited if work is merged else work for work in KNOWLEDGE.observations.works
    )
    knowledge = replace(
        KNOWLEDGE, observations=replace(KNOWLEDGE.observations, works=works)
    )

    counted = finished(knowledge=knowledge)

    assert merged.title in [piece.title for piece in counted.pieces]
    assert (
        counted.merge_count_since(credit=MergeCredit.SESSION_COMMITS, first_day=MONDAY)
        == 1
    )


def test_a_note_of_what_was_merged_that_day_is_no_second_piece():
    """
    The menu was merged on the day the owner noted it, in other letters.
    """
    titles = [piece.title for piece in finished().pieces if piece.day == MONDAY]

    assert titles == ["Fold the menu"]


def test_work_a_reader_was_unsure_of_is_named_and_not_counted_for_the_phd():
    """
    The figures served it, the search may have.
    """
    areas_by_title = {piece.title: piece.area_names for piece in finished().pieces}

    assert areas_by_title["Draw the figures by a script"] == ("thesis",)
    assert areas_by_title["Search all notes"] == ("tooling",)
    assert finished().unsure_titles == ("Search all notes",)


def test_a_judgement_is_found_by_the_pull_request_of_the_work():
    """
    The reader knew the work only as its pull request.
    """
    [figures] = [
        judged for judged in KNOWLEDGE.finished_parts.works if judged.is_for_phd
    ]
    by_number = FinishedParts.from_json(
        data={"works": [{**figures.to_json(), "work": "owner/repo#9"}]}
    )
    pieces = finished(knowledge=replace(KNOWLEDGE, finished_parts=by_number)).pieces

    assert ("thesis",) in [piece.area_names for piece in pieces if piece.was_merged]


def test_noted_work_is_part_of_the_pace():
    """
    Four weeks with a note of half a day each are enough to know it.
    """
    [note] = [
        note for note in KNOWLEDGE.work_notes.notes if note.text == "Related work"
    ]
    notes = WorkNotes(
        notes=tuple(
            replace(note, day=date(2030, 1, day_of_month))
            for day_of_month in (1, 8, 15)
        )
        + (replace(note, day=date(2029, 12, 24)),)
    )
    pace = finished(knowledge=replace(KNOWLEDGE, work_notes=notes)).pace_of(
        area_name="thesis"
    )

    assert (pace.lowest, pace.highest) == (0, NotedLength.HALF_DAY.points)
