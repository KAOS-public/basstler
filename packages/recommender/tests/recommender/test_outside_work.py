"""
Tests for basstler.recommender.outside_work and for what the day's list does with work
of repositories no ranking covers.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any

import pytest

from basstler.github.states import RestPullRequestState
from basstler.github.repository import Repository
from basstler.recommender.absence import AbsenceReason
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import BenefitOrder
from basstler.recommender.day_plan import DayPlan, DayPlanner, HiddenReason
from basstler.recommender.exceptions import UndeclaredFocusArea
from basstler.recommender.observations import (
    Observations,
    ObservedSource,
    RepositoryListing,
    ObservedWork,
    SentReview,
)
from basstler.recommender.outside_work import (
    OutsideWork,
    OutsideWorks,
    OutsideWorkState,
)
from basstler.recommender.owner_settings import NewWorkRule
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_inputs import Beneficiary, BenefitSize
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.work_reference import (
    ExtraWorkReference,
    IssueReference,
    WorkReference,
)
from basstler.recommender.work_task import TaskKind
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile

from .ranked_work_builders import item_reference

MONDAY = date(2030, 1, 21)
"""
The day being planned.
"""

OUTSIDE_KNOWLEDGE = OwnerKnowledge.read_from(
    folder=DailyListDataset.OUTSIDE_INPUTS.value
)
"""
An owner who knows only of work outside the ranking.
"""

SOUP = "Write the soup of the day on the board"
"""
The title of the idea that helps their tools.
"""

BUTTON = "Choose the words on the oven's button"
"""
The title of the question that waits for their answer.
"""


def morning_policy() -> PriorityPolicy:
    """
    :return: A policy declaring the area the work counts for.
    """
    return PriorityPolicy.from_yaml(
        text=TextFile(path=PriorityPolicyFile.MORNING.value).read()
    )


def plan_day(*, knowledge: OwnerKnowledge) -> DayPlan:
    """
    :param knowledge: What the owner knows.
    :return: The day's list when no plan holds anything they can do.
    """
    order = BenefitOrder(day=MONDAY)
    return DayPlanner(
        policy=morning_policy(),
        knowledge=knowledge,
        benefit_order=order,
        orders=(order,),
        new_work=NewWorkRule.FREE,
    ).plan(tasks=())


def assessed(*, knowledge: OwnerKnowledge) -> dict[str, AssessedTask]:
    """
    :param knowledge: What the owner knows.
    :return: Everything they can do, by its title.
    """
    tasks = knowledge.assess(
        tasks=knowledge.own_tasks(ranked=(), waiting=()),
        policy=morning_policy(),
        day=MONDAY,
    )
    return {task.title: task for task in tasks}


def open_pull_request(*, number: int, **fields: Any) -> SeenPullRequest:
    """
    :param number: A pull request of the repository no ranking covers.
    :param fields: What else was read of it.
    :return: What a look saw of it.
    """
    return SeenPullRequest(
        repository=Repository.parse(text="example/kitchen"),
        number=number,
        state=RestPullRequestState.OPEN,
        read_at=datetime(2030, 1, 21, 6, tzinfo=UTC),
        **fields,
    )


def seen(*pull_requests: SeenPullRequest) -> OwnerKnowledge:
    """
    :param pull_requests: Open pull requests of the repository.
    :return: The owner of the outside work after a look saw them.
    """
    return replace(
        OUTSIDE_KNOWLEDGE,
        observations=Observations(waiting_pull_requests=pull_requests),
    )


# %% what is listed


def test_only_work_that_is_the_owners_turn_is_theirs_to_do():
    """
    Work that waits for something and work a colleague took over is not.
    """
    tasks = assessed(knowledge=OUTSIDE_KNOWLEDGE)

    assert {title: task.task_kind for title, task in tasks.items()} == {
        SOUP: TaskKind.WRITE,
        BUTTON: TaskKind.ANSWER,
        "Sort the spoons": TaskKind.BUILD,
    }


def test_work_that_helps_no_ranked_beneficiary_is_not_listed_but_linked():
    """
    Although it was judged to help the daily work a little.
    """
    plan = plan_day(knowledge=OUTSIDE_KNOWLEDGE)

    assert {entry.task.title for entry in plan.entries} == {SOUP, BUTTON}
    assert plan.hidden_counts == {HiddenReason.HELPS_NOBODY: 1}


def test_an_answer_that_takes_minutes_says_what_to_do_and_counts_its_time():
    """
    An hour counts as much as an hour of noted work, in whole points.
    """
    task = assessed(knowledge=OUTSIDE_KNOWLEDGE)[BUTTON]

    assert task.minutes == 60
    assert task.ledger_points == 2
    assert task.start.text == "one choice of words; then it lands with #8"
    assert task.start.url == "https://github.com/example/kitchen/pull/7"


def test_an_area_the_policy_does_not_declare_is_refused():
    """
    As for every other input.
    """
    works = OUTSIDE_KNOWLEDGE.outside_works
    knowledge = replace(
        OUTSIDE_KNOWLEDGE,
        outside_works=replace(
            works, items=(replace(works.items[0], focus_area_name="cooking"),)
        ),
    )

    with pytest.raises(UndeclaredFocusArea):
        knowledge.refuse_names_undeclared_in(policy=morning_policy())


# %% what ranks


def test_only_the_judgements_two_readers_agree_on_rank():
    """
    The others are kept beside them, to be shown.
    """
    task = assessed(knowledge=OUTSIDE_KNOWLEDGE)[SOUP]

    assert {b.beneficiary: b.size for b in task.benefits} == {
        Beneficiary.TOOLS: BenefitSize.SOME,
        Beneficiary.PHD: BenefitSize.NONE,
    }
    assert {b.beneficiary: b.size for b in task.benefits_only_shown} == {
        Beneficiary.DAILY_WORK: BenefitSize.LOT
    }


# %% its pull requests


def test_its_pull_requests_are_not_reviews_of_their_own():
    """
    Neither those of work that is the owner's turn nor those of work that is not; one
    nobody read before is.
    """
    tasks = assessed(
        knowledge=seen(
            *(
                open_pull_request(number=number, title=f"change {number}")
                for number in (7, 8, 9, 30)
            )
        )
    )

    assert set(tasks) == {SOUP, BUTTON, "Sort the spoons", "change 30"}
    assert tasks[BUTTON].task_kind is TaskKind.ANSWER


def test_a_review_begun_on_one_of_them_is_listed_still():
    """
    Its comments help nobody until they are sent.
    """
    tasks = assessed(
        knowledge=seen(
            open_pull_request(number=9, title="change 9", unsent_comment_count=2)
        )
    )

    assert tasks["change 9"].unsent_comment_count == 2


# %% how its end is known

KITCHEN = Repository.parse(text="example/kitchen")
"""
The repository no ranking covers.
"""

PULL_REQUEST = IssueReference(repository=KITCHEN, number=30)
"""
One of its pull requests.
"""


def kitchen_read(*, problem: str | None = None, **observed: Any) -> Observations:
    """
    :param problem: Why its pull requests could not be read, ``None`` when they were.
    :param observed: What else was seen.
    :return: What a look saw that asked for its pull requests.
    """
    return Observations(
        sources=(
            ObservedSource(
                name=RepositoryListing.PULL_REQUESTS.source_name(repository=KITCHEN),
                problem=problem,
            ),
        ),
        **observed,
    )


def only_task(
    *, work: WorkReference, task_kind: TaskKind, observations: Observations
) -> AssessedTask:
    """
    :param work: A piece of work outside the ranking.
    :param task_kind: What the owner does.
    :param observations: What the last look saw.
    :return: What is known of it when there is nothing else.
    """
    outside = OutsideWork(
        work=work,
        title="The new menu",
        task_kind=task_kind,
        focus_area_name="tooling",
        state=OutsideWorkState.IDEA,
    )
    knowledge = replace(
        OUTSIDE_KNOWLEDGE,
        outside_works=OutsideWorks(items=(outside,)),
        observations=observations,
    )
    return assessed(knowledge=knowledge)["The new menu"]


@pytest.mark.parametrize(
    ("task_kind", "observations", "is_visible"),
    [
        (TaskKind.REVIEW, kitchen_read(), True),
        (TaskKind.BUILD, kitchen_read(), True),
        (TaskKind.WRITE, kitchen_read(), True),
        (TaskKind.ANSWER, kitchen_read(), False),
        (TaskKind.READ, kitchen_read(), False),
        (TaskKind.DECIDE, kitchen_read(), False),
        (TaskKind.REVIEW, kitchen_read(problem="gone"), False),
        (TaskKind.BUILD, kitchen_read(problem="gone"), False),
        (TaskKind.REVIEW, Observations(), False),
    ],
)
def test_the_end_of_outside_work_is_visible_only_where_a_look_can_see_it(
    task_kind: TaskKind, observations: Observations, is_visible: bool
):
    """
    A step that leaves its page open shows nowhere, but a review does.
    """
    task = only_task(work=PULL_REQUEST, task_kind=task_kind, observations=observations)

    assert task.has_visible_end is is_visible


@pytest.mark.parametrize(
    ("task_kind", "pull_request", "is_visible"),
    [
        (TaskKind.BUILD, None, True),
        (TaskKind.REVIEW, None, False),
        (TaskKind.REVIEW, open_pull_request(number=30), True),
        (TaskKind.READ, open_pull_request(number=30), False),
    ],
)
def test_the_end_of_an_item_of_a_plan_is_visible_once_the_item_was_seen(
    task_kind: TaskKind, pull_request: SeenPullRequest | None, is_visible: bool
):
    """
    Its review needs a pull request that was read.
    """
    menu = item_reference("menu")
    seen_item = ObservedWork(work=menu, pull_request=pull_request)

    task = only_task(
        work=menu, task_kind=task_kind, observations=kitchen_read(works=(seen_item,))
    )

    assert task.has_visible_end is is_visible


@pytest.mark.parametrize("task_kind", [TaskKind.BUILD, TaskKind.REVIEW])
def test_the_end_of_work_with_no_page_is_never_visible(task_kind: TaskKind):
    """
    Nor of an item no look saw.
    """
    assert [
        only_task(
            work=work, task_kind=task_kind, observations=kitchen_read()
        ).has_visible_end
        for work in (ExtraWorkReference(identifier="menu"), item_reference("menu"))
    ] == [False, False]


@pytest.mark.parametrize(
    ("task_kind", "covers_newest_commit", "absence_reason"),
    [
        (TaskKind.REVIEW, True, AbsenceReason.STEP_DONE),
        (TaskKind.REVIEW, False, None),
        (TaskKind.ANSWER, True, None),
    ],
)
def test_a_review_sent_on_the_newest_commit_ends_an_outside_review(
    task_kind: TaskKind,
    covers_newest_commit: bool,
    absence_reason: AbsenceReason | None,
):
    """
    A new commit brings it back, and no other step ends with it.
    """
    sent = SentReview(
        pull_request=PULL_REQUEST,
        day=MONDAY,
        covers_newest_commit=covers_newest_commit,
    )

    task = only_task(
        work=PULL_REQUEST,
        task_kind=task_kind,
        observations=kitchen_read(sent_reviews=(sent,)),
    )

    assert task.absence_reason is absence_reason
