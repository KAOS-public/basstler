"""
Tests for basstler.recommender.extra_work and for what the day's list does with work no
plan holds, work put off and work done.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pydantic
import pytest

from basstler.github.states import RestPullRequestState
from basstler.recommender.absence import AbsenceReason
from basstler.recommender.assessed_task import OwnerKnowledge
from basstler.recommender.benefit_order import BenefitOrder
from basstler.recommender.day_plan import (
    DayPlan,
    DayPlanner,
    HiddenReason,
    ListingReason,
)
from basstler.recommender.commitments import Commitment, Commitments
from basstler.recommender.exceptions import DatedWorkNotListed, UndeclaredFocusArea
from basstler.recommender.extra_work import ExtraWork, ExtraWorks
from basstler.recommender.goals import Goal, Goals, WorkResult
from basstler.recommender.observations import (
    ObservationCertainty,
    Observations,
    ObservedEnd,
    ObservedWork,
)
from basstler.recommender.owner_settings import (
    OwnerSettings,
    ToolsScope,
    ToolsScopeSetting,
)
from basstler.recommender.page_answers import (
    PageAnswers,
    QuestionAnswer,
    QuestionKind,
    StillWantedOption,
)
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_inputs import (
    Beneficiary,
    BenefitJudgements,
    BenefitSize,
    Correction,
    Corrections,
    EvidenceBasis,
    SetAsideReason,
    WorkDone,
    WorkLog,
)
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.snoozed_work import SnoozedWork, SnoozedWorks
from basstler.recommender.work_reference import ExtraWorkReference, WorkReference
from basstler.recommender.work_task import TaskKind, WorkTask
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile

from .ranked_work_builders import REPOSITORY, benefit, item_reference, open_tasks
from basstler_testing.manifest_builders import manifest_item

MONDAY = date(2030, 1, 21)
"""
The day being planned, the first of its week.
"""

EXTRA_WORKS = ExtraWorks.read_from(folder=DailyListDataset.MORNING_INPUTS.value)
"""
The dataset's extra work: a decision that unblocks a chapter, a text to read and a
decision whose last day is over.
"""

DECISION, READING, LAPSED = EXTRA_WORKS.works
"""
Each piece of it.
"""


def chapter_waiting(*, deadline: date | None) -> OwnerKnowledge:
    """
    :param deadline: The last day a chapter is of use, ``None`` without one.
    :return: An owner whose judged thesis chapter waits for a decision of theirs.
    """
    chapter = item_reference("chapter")
    decision = replace(DECISION, unblocks=(chapter,))
    return OwnerKnowledge(
        benefits=BenefitJudgements(
            judgements=(
                benefit("chapter", size=BenefitSize.LOT, beneficiary=Beneficiary.PHD),
            )
        ),
        corrections=Corrections(
            corrections=(
                Correction(work=chapter, focus_area_name="thesis", deadline=deadline),
            )
        ),
        extra_work=ExtraWorks(works=(decision, READING, LAPSED)),
    )


def plan_day(
    *tasks: WorkTask,
    knowledge: OwnerKnowledge,
    day: date = MONDAY,
    fallback: ExtraWork | None = None,
) -> DayPlan:
    """
    :param tasks: What the plans hold that the owner can do now.
    :param knowledge: What they know.
    :param day: The day to plan.
    :param fallback: What an otherwise empty list holds.
    :return: That day's list by the benefit order.
    """
    order = BenefitOrder(day=day)
    return DayPlanner(
        policy=PriorityPolicy.from_yaml(
            text=TextFile(path=PriorityPolicyFile.MORNING.value).read()
        ),
        knowledge=knowledge,
        benefit_order=order,
        orders=(order,),
        fallback=fallback,
    ).plan(tasks=tasks)


def items(*identifiers: str, area: str = "teaching") -> tuple[WorkTask, ...]:
    """
    :param identifiers: Plan items, each titled by its identifier.
    :param area: The focus area their plan gives them.
    :return: The tasks starting them.
    """
    return open_tasks(
        *(
            manifest_item(identifier, title=identifier, focus=area, size="S")
            for identifier in identifiers
        )
    )


def listed(plan: DayPlan) -> list[str]:
    """
    :param plan: A day's list.
    :return: The title of each entry.
    """
    return [entry.task.title for entry in plan.entries]


# %% the file


def test_extra_work_says_whom_it_helps_and_why():
    """
    A benefit without a reason or basis of its own takes the work's.
    """
    [decision_benefit] = DECISION.judgements
    [reading_benefit] = READING.judgements

    assert (decision_benefit.reason, decision_benefit.basis) == (
        DECISION.why,
        EvidenceBasis.ONCE,
    )
    assert reading_benefit.reason == READING.benefits[Beneficiary.PHD].reason
    assert reading_benefit.basis is EvidenceBasis.ONCE
    assert reading_benefit.work == ExtraWorkReference(identifier="read-survey")


def test_two_pieces_of_extra_work_of_one_name_are_refused():
    """
    Every private file names the work by it.
    """
    with pytest.raises(pydantic.ValidationError):
        ExtraWorks(works=(READING, READING))


def test_extra_work_of_an_area_the_policy_lacks_is_refused():
    """
    As an area a correction names is.
    """
    astray = replace(READING, focus_area_name="gardening")

    with pytest.raises(UndeclaredFocusArea) as refused:
        plan_day(knowledge=OwnerKnowledge(extra_work=ExtraWorks(works=(astray,))))

    assert refused.value.focus_area_names == ("gardening",)


# %% extra work on the list


def test_a_decision_near_work_waits_for_comes_first_and_says_so():
    """
    The chapter is due within two weeks, so the decision comes before it and before
    everything judged to help more, and the chapter is not listed yet.
    """
    due = MONDAY + timedelta(days=10)
    plan = plan_day(
        *items("chapter", area="thesis"), knowledge=chapter_waiting(deadline=due)
    )
    first = plan.entries[0]

    assert listed(plan) == [DECISION.title, READING.title]
    assert first.listed_because is ListingReason.FREES_DATED_WORK
    assert (first.task.freed_work.title, first.task.deadline) == ("chapter", due)
    assert any(
        "chapter" in contribution.explanation for contribution in first.contributions
    )
    assert plan.hidden_counts == {
        AbsenceReason.WAITS_FOR_OWNER: 1,
        AbsenceReason.LAPSED: 1,
    }


def test_dated_work_that_waits_for_a_decision_is_reported():
    """
    It cannot be done today although it is due soon.
    """
    due = MONDAY + timedelta(days=10)
    plan = plan_day(
        *items("chapter", area="thesis"), knowledge=chapter_waiting(deadline=due)
    )

    assert [
        (finding.title, finding.reason)
        for finding in plan.findings
        if isinstance(finding, DatedWorkNotListed)
    ] == [("chapter", AbsenceReason.WAITS_FOR_OWNER)]


def test_a_decision_taken_frees_what_waited():
    """
    And does not come back, however long ago it was taken.
    """
    decided = WorkDone(
        focus_area_name="thesis",
        day=MONDAY - timedelta(days=60),
        points=1,
        work=DECISION.reference,
    )
    knowledge = replace(
        chapter_waiting(deadline=None), work_log=WorkLog(work_done=(decided,))
    )
    plan = plan_day(*items("chapter", area="thesis"), knowledge=knowledge)

    assert sorted(listed(plan)) == sorted(["chapter", READING.title])
    assert plan.hidden_counts[AbsenceReason.DONE] == 1


def test_the_owners_judgement_replaces_what_the_extra_work_says_of_itself():
    """
    For the beneficiary it is about.
    """
    [own] = READING.judgements
    knowledge = replace(
        OwnerKnowledge(extra_work=ExtraWorks(works=(READING,))),
        benefits=BenefitJudgements(judgements=(replace(own, size=BenefitSize.LOT),)),
    )
    [entry] = plan_day(knowledge=knowledge).entries

    assert entry.task.sizes_by_beneficiary[Beneficiary.PHD] is BenefitSize.LOT


def test_a_list_nothing_is_left_for_holds_the_fallback():
    """
    And holds nothing else beside it.
    """
    policy = PriorityPolicy.from_yaml(
        text=TextFile(path=PriorityPolicyFile.MORNING.value).read()
    )
    fallback = ExtraWork.next_step_under(policy=policy)
    plan = plan_day(knowledge=OwnerKnowledge(), fallback=fallback)
    [entry] = plan.entries

    assert (entry.task.title, entry.task.focus_area_name) == (fallback.title, "thesis")
    assert entry.listed_because is ListingReason.NOTHING_ELSE
    assert listed(
        plan_day(
            knowledge=OwnerKnowledge(extra_work=ExtraWorks(works=(READING,))),
            fallback=fallback,
        )
    ) == [READING.title]


def decision_on_the_next_step() -> ExtraWork:
    """
    :return: What a list holds that would be empty.
    """
    return ExtraWork.next_step_under(
        policy=PriorityPolicy.from_yaml(
            text=TextFile(path=PriorityPolicyFile.MORNING.value).read()
        )
    )


@pytest.mark.parametrize(
    ("days_since", "is_listed"), [(0, False), (1, True)], ids=["today", "yesterday"]
)
def test_the_fallback_is_not_listed_again_on_the_day_it_was_done(
    days_since: int, is_listed: bool
):
    """
    An empty list says more than the same decision again.
    """
    fallback = decision_on_the_next_step()
    decided = WorkDone(
        focus_area_name=fallback.focus_area_name,
        day=MONDAY - timedelta(days=days_since),
        points=0,
        task_kind=fallback.task_kind,
        work=fallback.reference,
    )
    plan = plan_day(
        knowledge=OwnerKnowledge(work_log=WorkLog(work_done=(decided,))),
        fallback=fallback,
    )

    assert listed(plan) == ([fallback.title] if is_listed else [])


@pytest.mark.parametrize(
    ("until", "is_listed"),
    [(None, False), (MONDAY + timedelta(days=1), False), (MONDAY, True)],
)
def test_the_fallback_is_not_listed_while_it_is_put_off(
    until: date | None, is_listed: bool
):
    """
    As any other work is not.
    """
    fallback = decision_on_the_next_step()
    snoozed = SnoozedWorks(
        works=(SnoozedWork(work=fallback.reference, until=until, reason="Later."),)
    )
    plan = plan_day(knowledge=OwnerKnowledge(snoozed=snoozed), fallback=fallback)

    assert listed(plan) == ([fallback.title] if is_listed else [])


# %% work put off and work done


def put_off(*days: date, until: date | None, work: WorkReference) -> SnoozedWorks:
    """
    :param days: The days the work was put off on.
    :param until: The first day it may be listed again each time.
    :param work: The work.
    :return: The file saying so.
    """
    return SnoozedWorks(
        works=tuple(
            SnoozedWork(work=work, until=until, reason="", put_off_on=day)
            for day in days
        )
    )


def helpful(identifier: str, **knowledge: Any) -> OwnerKnowledge:
    """
    :param identifier: An item judged to help.
    :param knowledge: What the owner knows beside that.
    :return: What they know.
    """
    return OwnerKnowledge(
        benefits=BenefitJudgements(judgements=(benefit(identifier),)), **knowledge
    )


@pytest.mark.parametrize(
    ("until", "hidden_counts"),
    [
        (MONDAY, {}),
        (MONDAY + timedelta(days=1), {AbsenceReason.PUT_OFF: 1}),
        (None, {AbsenceReason.PUT_OFF_FOR_GOOD: 1}),
    ],
)
def test_work_put_off_returns_on_its_day(
    until: date | None, hidden_counts: dict[AbsenceReason, int]
):
    """
    Not before it, and never when it has none.
    """
    snoozed = put_off(
        MONDAY - timedelta(days=3), until=until, work=item_reference("sheet")
    )
    plan = plan_day(*items("sheet"), knowledge=helpful("sheet", snoozed=snoozed))

    assert plan.hidden_counts == hidden_counts


def test_work_put_off_on_three_days_is_asked_about():
    """
    Twice on one day counts once, so the third day decides.
    """
    first, second, third = (MONDAY - timedelta(days=ago) for ago in (30, 20, 10))
    twice = put_off(first, first, second, until=second, work=item_reference("sheet"))
    thrice = put_off(first, second, third, until=MONDAY, work=item_reference("sheet"))

    assert listed(
        plan_day(*items("sheet"), knowledge=helpful("sheet", snoozed=twice))
    ) == ["sheet"]
    assert plan_day(
        *items("sheet"), knowledge=helpful("sheet", snoozed=thrice)
    ).hidden_counts == {AbsenceReason.ASKED_ABOUT: 1}


def test_work_still_wanted_is_listed_again():
    """
    Only days it was put off after the answer count from then on.
    """
    days = tuple(MONDAY - timedelta(days=ago) for ago in (30, 20, 10))
    snoozed = put_off(*days, until=MONDAY, work=item_reference("sheet"))
    kept = QuestionAnswer(
        kind=QuestionKind.STILL_WANTED,
        title="sheet",
        option=StillWantedOption.KEEP,
        option_text="Yes, keep it",
        answered_at=datetime(2030, 1, 20, 9, tzinfo=UTC),
        work=item_reference("sheet"),
    )
    plan = plan_day(
        *items("sheet"),
        knowledge=helpful(
            "sheet", snoozed=snoozed, page_answers=PageAnswers(questions=(kept,))
        ),
    )

    assert listed(plan) == ["sheet"]


DONE_SHEET = WorkDone(
    focus_area_name="teaching", day=MONDAY, points=1, work=item_reference("sheet")
)
"""
The sheet, which the owner did although its plan still holds it.
"""


@pytest.mark.parametrize("days_later", [1, 7, 60])
def test_plan_work_said_to_be_done_stays_off_the_list(days_later: int):
    """
    However long its plan still holds it.
    """
    plan = plan_day(
        *items("sheet"),
        knowledge=helpful("sheet", work_log=WorkLog(work_done=(DONE_SHEET,))),
        day=MONDAY + timedelta(days=days_later),
    )

    assert plan.hidden_counts == {AbsenceReason.DONE: 1}


@pytest.mark.parametrize(
    ("days_later", "hidden"), [(1, {AbsenceReason.STEP_DONE: 1}), (7, {})]
)
def test_a_step_done_comes_back_after_a_week_while_its_work_goes_on(
    days_later: int, hidden: dict[AbsenceReason, int]
):
    """
    A pull request that is still open is not over because the owner did their part.
    """
    reviewed = replace(DONE_SHEET, task_kind=TaskKind.REVIEW)
    plan = plan_day(
        *items("sheet"),
        knowledge=helpful(
            "sheet",
            work_log=WorkLog(work_done=(reviewed,)),
            observations=Observations(
                works=(
                    ObservedWork(work=DONE_SHEET.work, pull_request=OPEN_PULL_REQUEST),
                )
            ),
        ),
        day=MONDAY + timedelta(days=days_later),
    )

    assert plan.hidden_counts == hidden


def test_doing_what_an_open_pull_request_needed_does_not_end_it():
    """
    Its next step is offered as soon as it needs another one.
    """
    built = replace(DONE_SHEET, task_kind=TaskKind.BUILD)
    knowledge = helpful(
        "sheet",
        work_log=WorkLog(work_done=(built,)),
        observations=Observations(
            works=(ObservedWork(work=DONE_SHEET.work, pull_request=OPEN_PULL_REQUEST),)
        ),
    )

    plan = plan_day(*items("sheet"), knowledge=knowledge, day=MONDAY)

    assert [entry.task.task_kind for entry in plan.entries] == [TaskKind.REVIEW]


@pytest.mark.parametrize(
    ("still_open_on", "titles"),
    [(MONDAY, []), (MONDAY + timedelta(days=7), ["sheet"])],
    ids=["said the same day", "said later"],
)
def test_done_work_the_owner_later_calls_open_is_listed_again(
    still_open_on: date, titles: list[str]
):
    """
    Their last word holds.
    """
    correction = Correction(work=DONE_SHEET.work, still_open_on=still_open_on)
    plan = plan_day(
        *items("sheet"),
        knowledge=helpful(
            "sheet",
            work_log=WorkLog(work_done=(DONE_SHEET,)),
            corrections=Corrections(corrections=(correction,)),
        ),
        day=MONDAY + timedelta(days=8),
    )

    assert listed(plan) == titles


@pytest.mark.parametrize(("days_later", "is_asked"), [(6, False), (7, True)])
def test_done_work_its_plan_still_calls_open_is_asked_about_after_a_week(
    days_later: int, is_asked: bool
):
    """
    With what the owner said as the reason.
    """
    plan = plan_day(
        *items("sheet"),
        knowledge=helpful("sheet", work_log=WorkLog(work_done=(DONE_SHEET,))),
        day=MONDAY + timedelta(days=days_later),
    )

    assert [
        (question.kind, question.work, question.is_landing_proven)
        for question in plan.questions
    ] == [(QuestionKind.FINISHED, DONE_SHEET.work, False)] * is_asked


# %% areas


def test_work_of_two_areas_counts_half_for_each():
    """
    Two pieces of a point each fill one point of the capped tooling and one of the
    startup work.
    """
    knowledge = OwnerKnowledge(
        benefits=BenefitJudgements(judgements=(benefit("one"), benefit("two"))),
        settings=OwnerSettings(settings=(ToolsScopeSetting(value=ToolsScope.HALF),)),
    )
    plan = plan_day(*items("one", "two", area="startup"), knowledge=knowledge)

    assert [entry.task.points_by_area for entry in plan.entries] == [
        {"tooling": 0.5, "startup": 0.5}
    ] * 2


def test_unjudged_extra_work_is_asked_about_rather_than_ranked():
    """
    As work of a plan is.
    """
    unjudged = replace(READING, benefits={})
    plan = plan_day(knowledge=OwnerKnowledge(extra_work=ExtraWorks(works=(unjudged,))))

    assert [entry.listed_because for entry in plan.entries] == [ListingReason.FIND_OUT]
    assert HiddenReason.BENEFIT_UNKNOWN not in plan.hidden_counts


# %% reading and writing the next thing needs

COMPARISON = item_reference("comparison")
"""
The plan item something is read for.
"""

FIRST_STEP = item_reference("first-step")
"""
What it waits for.
"""

DRAFT = replace(READING, identifier="draft", task_kind=TaskKind.WRITE, needed_by=None)
"""
Something to write.
"""

SEEN_AT = datetime(2030, 1, 21, 6, tzinfo=UTC)
"""
When the work was looked at last.
"""

OPEN_PULL_REQUEST = SeenPullRequest(
    repository=REPOSITORY,
    number=3,
    state=RestPullRequestState.OPEN,
    read_at=SEEN_AT,
)
"""
A pull request of work under way.
"""


def reason_against(extra: ExtraWork, **knowledge: Any) -> AbsenceReason | None:
    """
    :param extra: Work no plan holds.
    :param knowledge: What the owner knows besides.
    :return: Why it is off today's list, ``None`` when it is offered.
    """
    owner = OwnerKnowledge(extra_work=ExtraWorks(works=(extra,)), **knowledge)
    (task,) = owner.extra_work.tasks
    return owner.absence_reason_of(task=task, day=MONDAY)


def seen(*works: ObservedWork) -> Observations:
    """
    :param works: What was seen of some work.
    :return: What the last look saw, no more than that.
    """
    return Observations(made_at=SEEN_AT, works=works)


def finished(work: WorkReference) -> ObservedWork:
    """
    :param work: A piece of work.
    :return: It, seen to be finished.
    """
    return ObservedWork(
        work=work,
        end=ObservedEnd(
            state=SetAsideReason.FINISHED,
            certainty=ObservationCertainty.CERTAIN,
            proof_text="Its code is there.",
            seen_at=MONDAY,
        ),
    )


@pytest.mark.parametrize(
    ("observations", "expected"),
    [
        pytest.param(seen(ObservedWork(work=COMPARISON)), None, id="can-begin"),
        pytest.param(
            seen(
                ObservedWork(work=COMPARISON, waits_for=(FIRST_STEP,)),
                ObservedWork(work=FIRST_STEP),
            ),
            AbsenceReason.COMES_BEFORE_LATER_WORK,
            id="waits-for-open-work",
        ),
        pytest.param(
            seen(
                ObservedWork(work=COMPARISON, waits_for=(FIRST_STEP,)),
                ObservedWork(work=FIRST_STEP, pull_request=OPEN_PULL_REQUEST),
            ),
            None,
            id="waits-for-work-under-way",
        ),
        pytest.param(
            seen(
                ObservedWork(work=COMPARISON, waits_for=(FIRST_STEP,)),
                finished(FIRST_STEP),
            ),
            None,
            id="waits-for-finished-work",
        ),
        pytest.param(
            seen(finished(COMPARISON)), AbsenceReason.NOTHING_NEEDS_IT, id="is-over"
        ),
    ],
)
def test_something_is_read_just_before_the_work_that_needs_it(
    observations: Observations, expected: AbsenceReason | None
):
    """
    Not because it is free to start.
    """
    reading = replace(READING, needed_by=COMPARISON)

    assert reason_against(reading, observations=observations) is expected


def test_reading_for_no_work_is_not_offered():
    """
    Even with its summary made.
    """
    reading = replace(READING, needed_by=None)

    assert reason_against(reading) is AbsenceReason.NOTHING_NEEDS_IT


def test_reading_waits_for_its_summary():
    """
    The work it is for is next.
    """
    reading = replace(READING, summary_url=None)

    assert reason_against(reading) is AbsenceReason.SUMMARY_IS_MISSING


def test_reading_begins_with_the_summary():
    """
    And says how long that takes.
    """
    (task,) = ExtraWorks(works=(READING,)).tasks

    assert task.start.url == READING.summary_url
    assert f"{READING.summary_minutes} minutes" in task.start.text


@pytest.mark.parametrize(
    ("days_left", "expected"), [(0, None), (-1, AbsenceReason.KEPT_AS_MATERIAL)]
)
def test_something_is_written_for_a_goal_with_a_day_ahead(
    days_left: int, expected: AbsenceReason | None
):
    """
    Once the day passed it is material again.
    """
    paper = Goal(
        identifier="paper",
        title="The paper",
        focus_area_name="thesis",
        deadline=MONDAY + timedelta(days=days_left),
        works=(DRAFT.reference,),
    )

    assert reason_against(DRAFT, goals=Goals(goals=(paper,))) is expected


def test_writing_for_nothing_under_way_is_kept():
    """
    It returns when a paper or thesis takes it.
    """
    assert reason_against(DRAFT) is AbsenceReason.KEPT_AS_MATERIAL


def test_writing_the_owner_wants_by_a_day_is_offered():
    """
    They confirmed what it is for themselves.
    """
    wanted = Commitment(
        work=DRAFT.reference,
        result=WorkResult.THESIS,
        day=MONDAY + timedelta(days=7),
        given_at=datetime(2030, 1, 20, 9, tzinfo=UTC),
    )

    assert reason_against(DRAFT, commitments=Commitments(works=(wanted,))) is None
