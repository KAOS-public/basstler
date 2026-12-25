"""
Tests for basstler.recommender.work_order: the interchangeable orders of open work.
"""

from __future__ import annotations

from datetime import date
from random import Random

import pytest

from basstler.plan.model import ItemStatus
from basstler.plan.work_classification import WorkKind
from basstler.recommender.assessed_task import AssessedTask, OwnerKnowledge
from basstler.recommender.benefit_order import BenefitOrder, EqualWeightsOrder
from basstler.recommender.work_order import (
    OrderStrategy,
    RandomOrder,
    SmallestFirstOrder,
    TodayOrder,
    WorkOrder,
)
from basstler.recommender.work_ranker import WorkRanker

from basstler_testing.manifest_builders import manifest_item

from .ranked_work_builders import (
    PULL_REQUEST_NUMBER,
    RecordedIssues,
    open_pull_request_on,
    open_tasks,
    ranking_policy,
    repository_work,
    resolved_plan,
)

DAY = date(2030, 1, 21)
"""
The day the work is ordered on.
"""

ITEMS = (
    manifest_item("large-bug", kind=WorkKind.BUG.value, size="L"),
    manifest_item("small-feature", size="S"),
    manifest_item("unsized-upkeep", kind=WorkKind.MAINTENANCE.value),
    manifest_item("middling-feature", size="M"),
)
"""
A plan's items, each of another kind or size.
"""

ORDERS = (
    TodayOrder(policy=ranking_policy()),
    SmallestFirstOrder(),
    RandomOrder(seed=3),
    BenefitOrder(day=DAY),
    EqualWeightsOrder(day=DAY),
)
"""
One order of each strategy.
"""


def assessed(*items: dict) -> tuple[AssessedTask, ...]:
    """
    :param items: A plan's items, as a manifest writes them.
    :return: The items' tasks as every order is given them, nothing else known of them.
    """
    return OwnerKnowledge().assess(
        tasks=open_tasks(*items), policy=ranking_policy(), day=DAY
    )


def identifiers(tasks: tuple[AssessedTask, ...]) -> list[str]:
    """
    :param tasks: Tasks on plan items.
    :return: Their items' ids, in order.
    """
    return [task.item.identifier for task in tasks]


# %% every order


def test_every_strategy_has_an_order():
    """
    The strategies the command offers are those the tests below hold.
    """
    assert {order.strategy for order in ORDERS} == set(OrderStrategy)


@pytest.mark.parametrize("order", ORDERS, ids=lambda order: order.strategy)
def test_an_order_keeps_every_task_once(order: WorkOrder):
    """
    Ordering neither drops nor repeats work.
    """
    tasks = assessed(*ITEMS)

    assert sorted(identifiers(order.arrange(tasks=tasks))) == sorted(identifiers(tasks))


# %% each order


def test_todays_order_is_the_published_ranking():
    """
    Items, an open pull request and issues stand as :class:`WorkRanker` ranks them.
    """
    items = (
        *ITEMS,
        manifest_item(
            "open",
            status=ItemStatus.IN_PROGRESS.value,
            pull_request_number=PULL_REQUEST_NUMBER,
        ),
    )
    issues = (RecordedIssues.read().unassigned,)
    plan = resolved_plan(*items)
    open_pull_request_on(plan.plan.items[-1], draft=True)
    ranked = WorkRanker(policy=ranking_policy()).rank(
        repositories=[repository_work(plan, issues=issues)]
    )
    tasks = OwnerKnowledge().assess(
        tasks=open_tasks(*items, issues=issues), policy=ranking_policy(), day=DAY
    )

    assert [
        task.title for task in TodayOrder(policy=ranking_policy()).arrange(tasks=tasks)
    ] == [task.title for task in ranked.tasks]


def test_smallest_first_puts_work_of_unknown_effort_last():
    """
    Of an S, an M, an L and an item nothing sizes.
    """
    assert identifiers(SmallestFirstOrder().arrange(tasks=assessed(*ITEMS))) == [
        "small-feature",
        "middling-feature",
        "large-bug",
        "unsized-upkeep",
    ]


def test_a_random_order_is_the_same_for_one_seed_and_another_for_the_next():
    """
    Twenty tasks, whose given order does not matter.
    """
    tasks = assessed(*(manifest_item(f"item-{number}") for number in range(20)))
    shuffled = Random(0).sample(tasks, k=len(tasks))
    first = RandomOrder(seed=1).arrange(tasks=tasks)

    assert RandomOrder(seed=1).arrange(tasks=shuffled) == first
    assert RandomOrder(seed=2).arrange(tasks=tasks) != first
