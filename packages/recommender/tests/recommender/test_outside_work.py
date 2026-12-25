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
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import BenefitOrder
from basstler.recommender.day_plan import DayPlan, DayPlanner, HiddenReason
from basstler.recommender.exceptions import UndeclaredFocusArea
from basstler.recommender.observations import Observations
from basstler.recommender.owner_settings import NewWorkRule
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_inputs import Beneficiary, BenefitSize
from basstler.recommender.seen_pull_request import SeenPullRequest
from basstler.recommender.work_task import TaskKind
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DailyListDataset, PriorityPolicyFile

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
