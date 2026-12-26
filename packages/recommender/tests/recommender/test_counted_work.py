"""
Tests for basstler.recommender.counted_work and what it is made from: which work fills
the shares of a week.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from basstler.github.states import RestPullRequestState

from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.finish_pace import FinishedWork
from basstler.recommender.goal_outlook import GoalReview
from basstler.recommender.noted_work import CountOrigin, NotedLength, WorkNotes
from basstler.recommender.observations import (
    ObservationCertainty,
    ObservedEnd,
    ObservedWork,
)
from basstler.recommender.owner_identity import MergeCredit
from basstler.recommender.owner_settings import (
    OwnerSettings,
    ShareCounts,
    ShareCountsSetting,
)
from basstler.recommender.page_answers import (
    NotNeededAnswer,
    PageAnswers,
    QuestionAnswer,
    QuestionKind,
    StillWantedOption,
)
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.phd_problem import FinishedParts
from basstler.recommender.priority_policy import PriorityPolicy, SizeBucket
from basstler.recommender.private_inputs import (
    Correction,
    Corrections,
    SetAsideReason,
    SettingAside,
    WorkDone,
    WorkLog,
)
from basstler.recommender.shown_days import ListedTask, ShownDay, ShownDays
from basstler.recommender.weekly_ledger import WeeklyRhythm
from basstler.recommender.work_reference import WorkReference, WorkReferenceText
from basstler.recommender.work_task import TaskKind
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


# %% finished work of a kept list


def observed(*, title: str) -> ObservedWork:
    """
    :param title: What a piece of finished work is.
    :return: It as the last look saw it.
    """
    [work] = [work for work in KNOWLEDGE.observations.works if work.title == title]
    return work


def closed_issue() -> ObservedWork:
    """
    :return: An issue closed on Tuesday.
    """
    return ObservedWork(
        work=WorkReferenceText().read(value="owner/repo#12", read=None),
        title="Say what the oven is for",
        end=ObservedEnd(
            state=SetAsideReason.DONE_ELSEWHERE,
            certainty=ObservationCertainty.CERTAIN,
            proof_text="It was closed.",
            seen_at=date(2030, 1, 22),
        ),
    )


def closed_unmerged() -> ObservedWork:
    """
    :return: An item whose pull request was seen closed without a merge on Tuesday.
    """
    icons = observed(title="Draw new icons")
    return replace(
        icons,
        pull_request=replace(
            icons.pull_request,
            state=RestPullRequestState.CLOSED,
            was_merged=False,
            merged_on=None,
            merge_credit=None,
        ),
        end=ObservedEnd(
            state=SetAsideReason.SUPERSEDED,
            certainty=ObservationCertainty.LIKELY,
            proof_text="Its pull request #7 was closed without being merged.",
            seen_at=date(2030, 1, 22),
        ),
    )


def listing(
    *,
    work: WorkReference,
    day: date = MONDAY,
    task_kind: TaskKind = TaskKind.BUILD,
    points: float = 5,
) -> ShownDay:
    """
    :param work: A piece of work.
    :param day: The day of a list.
    :param task_kind: What the owner was to do.
    :param points: What it counted for the thesis.
    :return: That day with the work to be done.
    """
    return ShownDay(
        day=day,
        works=(work,),
        tasks=(
            ListedTask(
                work=work, task_kind=task_kind, points_by_area={"thesis": points}
            ),
        ),
    )


def seen_with(
    *, works: tuple[ObservedWork, ...], days: tuple[ShownDay, ...] = ()
) -> OwnerKnowledge:
    """
    :param works: What the last look saw.
    :param days: The lists of the days before.
    :return: The owner's inputs with both, and nothing said to be done.
    """
    return replace(
        KNOWLEDGE,
        observations=replace(KNOWLEDGE.observations, works=works),
        shown=ShownDays(days=days),
        work_log=WorkLog(),
    )


def points_from_lists(*, knowledge: OwnerKnowledge) -> dict[date, tuple[str, float]]:
    """
    :param knowledge: What the owner knows.
    :return: The area and the points of finished work of their lists by its day.
    """
    return points_of(
        origin=CountOrigin.LISTED,
        reviewed=review(knowledge=knowledge),
        counts=ShareCounts.MY_TIME,
    )


@pytest.mark.parametrize(
    ("work", "points_by_day"),
    [
        (observed(title="Search all notes"), {date(2030, 1, 23): ("thesis", 5)}),
        (
            observed(title="Draw the figures by a script"),
            {date(2030, 1, 23): ("thesis", 5)},
        ),
        (observed(title="Draw new icons"), {date(2030, 1, 22): ("thesis", 5)}),
        (closed_unmerged(), {}),
        (closed_issue(), {date(2030, 1, 22): ("thesis", 5)}),
    ],
    ids=[
        "a plan recorded it done",
        "its pull request was merged",
        "somebody else merged it",
        "its pull request was closed",
        "the issue was closed",
    ],
)
def test_work_of_a_kept_list_counts_on_the_day_it_is_seen_finished(
    work: ObservedWork, points_by_day: dict[date, tuple[str, float]]
):
    """
    With the points and the area it had on the list; a pull request that was closed
    without a merge finished nothing.
    """
    knowledge = seen_with(works=(work,), days=(listing(work=work.work),))

    assert points_from_lists(knowledge=knowledge) == points_by_day


def test_finished_work_that_was_on_no_list_does_not_count_as_the_owners_time():
    """
    Neither does work the list only asked about, nor work listed after its end.
    """
    figures = observed(title="Draw the figures by a script")
    asked = ShownDay(day=MONDAY, works=(figures.work,))
    too_late = listing(work=figures.work, day=THURSDAY)

    assert [
        points_from_lists(knowledge=seen_with(works=(figures,), days=days))
        for days in ((), (asked,), (too_late,))
    ] == [{}, {}, {}]


def test_work_that_is_over_without_being_done_counts_nothing():
    """
    Such as an issue closed as not planned.
    """
    issue = closed_issue()
    dropped = replace(issue, end=replace(issue.end, state=SetAsideReason.SUPERSEDED))
    knowledge = seen_with(works=(dropped,), days=(listing(work=dropped.work),))

    assert points_from_lists(knowledge=knowledge) == {}


def test_work_that_is_not_finished_does_not_count_yet():
    """
    It was put off for certain, or only a sentence says that it was replaced.
    """
    closed = closed_unmerged()
    put_off = replace(
        closed,
        pull_request=None,
        end=replace(
            closed.end,
            state=SetAsideReason.DEFERRED,
            certainty=ObservationCertainty.CERTAIN,
        ),
    )
    replaced = replace(closed, pull_request=None)

    assert [
        points_from_lists(
            knowledge=seen_with(works=(work,), days=(listing(work=work.work),))
        )
        for work in (put_off, replaced, replace(closed, pull_request=None, end=None))
    ] == [{}, {}, {}]


def test_work_listed_on_many_days_counts_once_as_last_listed():
    """
    A review leaves the work open, so what was to be built is what it counts for.
    """
    figures = observed(title="Draw the figures by a script")
    days = (
        listing(work=figures.work, points=5),
        listing(work=figures.work, day=date(2030, 1, 22), points=3),
        listing(
            work=figures.work,
            day=date(2030, 1, 23),
            task_kind=TaskKind.REVIEW,
            points=1,
        ),
    )

    assert points_from_lists(knowledge=seen_with(works=(figures,), days=days)) == {
        date(2030, 1, 23): ("thesis", 3)
    }


def test_work_listed_by_its_pull_request_counts_when_a_plan_names_it_later():
    """
    The list named #9, which is the pull request of an item now.
    """
    figures = observed(title="Draw the figures by a script")
    number = WorkReferenceText().read(value="owner/repo#9", read=None)
    knowledge = seen_with(works=(figures,), days=(listing(work=number),))

    assert points_from_lists(knowledge=knowledge) == {date(2030, 1, 23): ("thesis", 5)}


def test_work_the_owner_said_is_done_counts_once():
    """
    They pressed Done before it was seen finished.
    """
    figures = observed(title="Draw the figures by a script")
    done = WorkDone(
        focus_area_name="thesis",
        day=MONDAY,
        points=5,
        task_kind=TaskKind.BUILD,
        work=figures.work,
    )
    knowledge = replace(
        seen_with(works=(figures,), days=(listing(work=figures.work),)),
        work_log=WorkLog(work_done=(done,)),
    )
    counted = review(knowledge=knowledge).counted

    assert points_from_lists(knowledge=knowledge) == {}
    assert [
        piece.done for piece in counted.own_time if piece.origin is CountOrigin.LOGGED
    ] == [done]


@pytest.mark.parametrize(
    ("task_kind", "origin"),
    [(TaskKind.REVIEW, CountOrigin.REVIEW), (TaskKind.BUILD, CountOrigin.LISTED)],
)
def test_a_review_of_listed_work_counts_once(task_kind: TaskKind, origin: CountOrigin):
    """
    A review sent is seen on GitHub, and the merge of the same week is no second piece.
    """
    menu = observed(title="Fold the menu")
    reviewed = review(
        knowledge=seen_with(
            works=(menu,), days=(listing(work=menu.work, task_kind=task_kind),)
        )
    )

    assert [
        piece.origin
        for piece in reviewed.counted.own_time
        if piece.origin in (CountOrigin.REVIEW, CountOrigin.LISTED)
    ] == [origin]


@pytest.mark.parametrize("points", [1, 3])
def test_a_review_a_list_asked_for_counts_as_listed_on_the_day_it_was_sent(
    points: float,
):
    """
    With the points and the area of the list, whichever name it was listed by, and also
    when the work was merged that week.
    """
    menu = observed(title="Fold the menu")
    [sent] = KNOWLEDGE.observations.sent_reviews
    build = listing(work=menu.work, day=sent.day)
    asked = listing(
        work=sent.pull_request,
        day=sent.day,
        task_kind=TaskKind.REVIEW,
        points=points,
    )
    day = replace(build, tasks=(*build.tasks, *asked.tasks))

    assert points_of(
        origin=CountOrigin.REVIEW,
        reviewed=review(knowledge=seen_with(works=(menu,), days=(day,))),
        counts=ShareCounts.MY_TIME,
    ) == {sent.day: ("thesis", points)}


@pytest.mark.parametrize(
    ("days_listed", "days_counted"),
    [
        ((21,), (21,)),
        ((21, 22), (21, 23)),
        ((21, 22, 23), (21, 23)),
        ((20, 21), (21,)),
    ],
)
def test_a_review_a_list_asked_for_counts_once_each_time_it_was_listed(
    days_listed: tuple[int, ...], days_counted: tuple[int, ...]
):
    """
    Three commits were reviewed, on the 21st, the 23rd and the 24th.
    """
    [sent] = KNOWLEDGE.observations.sent_reviews
    asked = seen_with(
        works=(),
        days=tuple(
            listing(
                work=sent.pull_request,
                day=date(2030, 1, day_of_month),
                task_kind=TaskKind.REVIEW,
            )
            for day_of_month in days_listed
        ),
    )
    knowledge = replace(
        asked,
        observations=replace(
            asked.observations,
            sent_reviews=tuple(
                replace(sent, day=date(2030, 1, day_of_month))
                for day_of_month in (21, 23, 24)
            ),
        ),
    )

    assert points_of(
        origin=CountOrigin.REVIEW,
        reviewed=review(knowledge=knowledge),
        counts=ShareCounts.MY_TIME,
    ) == {date(2030, 1, day_of_month): ("thesis", 5) for day_of_month in days_counted}


def test_work_listed_as_a_review_counts_nothing_by_its_merge_alone():
    """
    A colleague merged it, and the owner never sent a review.
    """
    figures = observed(title="Draw the figures by a script")
    days = (listing(work=figures.work, task_kind=TaskKind.REVIEW),)

    assert points_from_lists(knowledge=seen_with(works=(figures,), days=days)) == {}


# %% work that was given up


def dropped_on(*, day: date, work: WorkReference) -> OwnerKnowledge:
    """
    :param day: A day.
    :param work: A piece of work.
    :return: The inputs of an owner who said then that they do not want it.
    """
    path = PageDocumentPath(
        collection=PageCollection.QUESTION_ANSWERS, identifier="asked"
    )
    return replace(
        KNOWLEDGE,
        corrections=Corrections(
            corrections=(
                Correction(
                    work=work,
                    page_answer=path,
                    set_aside=SettingAside(
                        reason=SetAsideReason.DEFERRED, explanation="Not wanted."
                    ),
                ),
            )
        ),
        page_answers=PageAnswers(
            questions=(
                QuestionAnswer(
                    kind=QuestionKind.STILL_WANTED,
                    title="Draw the figures",
                    option=StillWantedOption.DROP,
                    option_text="Drop",
                    answered_at=datetime(day.year, day.month, day.day, 9, tzinfo=UTC),
                    work=work,
                    page_answer=path,
                ),
            )
        ),
    )


@pytest.mark.parametrize(
    ("day_dropped", "is_counted"),
    [
        (date(2030, 1, 22), False),
        (date(2030, 1, 23), False),
        (date(2030, 1, 24), True),
    ],
    ids=["before the merge", "on the day of the merge", "after the merge"],
)
def test_dropped_work_that_is_merged_later_counts_nothing(
    day_dropped: date, is_counted: bool
):
    """
    It was merged on the 23rd.
    """
    figures = observed(title="Draw the figures by a script")
    listed = seen_with(works=(figures,), days=(listing(work=figures.work),))
    dropped = dropped_on(day=day_dropped, work=figures.work)
    knowledge = replace(
        listed, corrections=dropped.corrections, page_answers=dropped.page_answers
    )

    assert points_from_lists(knowledge=knowledge) == (
        {date(2030, 1, 23): ("thesis", 5)} if is_counted else {}
    )


def test_work_the_owner_went_on_without_counts_nothing_when_it_is_merged_later():
    """
    They said so on the page the day before.
    """
    figures = observed(title="Draw the figures by a script")
    knowledge = replace(
        seen_with(works=(figures,), days=(listing(work=figures.work),)),
        page_answers=PageAnswers(
            not_needed=(
                NotNeededAnswer(
                    work=figures.work,
                    day=date(2030, 1, 22),
                    words="Not needed.",
                    page_answer=PageDocumentPath(
                        collection=PageCollection.FEEDBACK, identifier="given"
                    ),
                ),
            )
        ),
    )

    assert points_from_lists(knowledge=knowledge) == {}


@pytest.mark.parametrize(
    ("reason", "is_counted"),
    [
        (SetAsideReason.HANDED_OVER, False),
        (SetAsideReason.NOT_MINE, False),
        (SetAsideReason.DONE_ELSEWHERE, True),
    ],
)
def test_merged_work_a_correction_gives_to_somebody_else_counts_nothing(
    reason: SetAsideReason, is_counted: bool
):
    """
    A correction written by hand names no day.
    """
    figures = observed(title="Draw the figures by a script")
    correction = Correction(
        work=figures.work,
        set_aside=SettingAside(reason=reason, explanation="Somebody said so."),
    )
    knowledge = replace(
        seen_with(works=(figures,), days=(listing(work=figures.work),)),
        corrections=Corrections(corrections=(correction,)),
    )

    assert points_from_lists(knowledge=knowledge) == (
        {date(2030, 1, 23): ("thesis", 5)} if is_counted else {}
    )


@pytest.mark.parametrize(
    ("day_set_aside", "is_counted"),
    [(date(2030, 1, 23), False), (date(2030, 1, 24), True)],
    ids=["on the day of the merge", "after the merge"],
)
def test_work_its_plan_handed_over_counts_nothing_when_it_is_merged_later(
    day_set_aside: date, is_counted: bool
):
    """
    Also once the plan recorded it finished.
    """
    figures = replace(
        observed(title="Draw the figures by a script"), set_aside_on=day_set_aside
    )
    knowledge = seen_with(works=(figures,), days=(listing(work=figures.work),))

    assert points_from_lists(knowledge=knowledge) == (
        {date(2030, 1, 23): ("thesis", 5)} if is_counted else {}
    )


def test_finished_work_of_a_list_is_no_second_landed_piece():
    """
    The other way to count takes the merge itself.
    """
    figures = observed(title="Draw the figures by a script")
    without, listed = (
        review(knowledge=seen_with(works=(figures,), days=days)).counted.landed
        for days in ((), (listing(work=figures.work),))
    )

    assert listed == without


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
