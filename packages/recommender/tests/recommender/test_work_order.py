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
from basstler.recommender.order_catalogue import OrderCatalogue
from basstler.recommender.private_inputs import Correction, Corrections
from basstler.recommender.work_order import (
    OrderStrategy,
    PlacingReason,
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
    item_reference,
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

ORDER_BY_STRATEGY = OrderCatalogue(policy=ranking_policy(), day=DAY).order_by_strategy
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
    Which names that strategy itself.
    """
    assert {
        strategy: order.strategy for strategy, order in ORDER_BY_STRATEGY.items()
    } == {strategy: strategy for strategy in OrderStrategy}


@pytest.mark.parametrize("order", ORDER_BY_STRATEGY.values(), ids=ORDER_BY_STRATEGY)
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


def test_no_correction_moves_todays_order():
    """
    The site ranks without them, whatever kind and size they name.
    """
    corrections = Corrections(
        corrections=(
            Correction(
                work=item_reference("middling-feature"),
                kind=WorkKind.BUG,
                size_bucket_name="S",
            ),
        )
    )
    corrected = OwnerKnowledge(corrections=corrections).assess(
        tasks=open_tasks(*ITEMS), policy=ranking_policy(), day=DAY
    )
    today = TodayOrder(policy=ranking_policy())

    assert today.places_of(tasks=corrected) == today.places_of(tasks=assessed(*ITEMS))


@pytest.mark.parametrize(
    ("order", "first", "second", "reason"),
    [
        (OrderStrategy.TODAY, {"kind": "bug"}, {"size": "S"}, PlacingReason.KIND),
        (OrderStrategy.TODAY, {"size": "S"}, {"size": "M"}, PlacingReason.SMALLER),
        (OrderStrategy.TODAY, {}, {}, PlacingReason.PUBLISHED_FIRST),
        (
            OrderStrategy.BENEFIT,
            {"size": "S"},
            {"size": "M"},
            PlacingReason.HIGHER_SUM,
        ),
        (OrderStrategy.BENEFIT, {}, {}, PlacingReason.PUBLISHED_FIRST),
        (OrderStrategy.SMALLEST_FIRST, {"size": "L"}, {}, PlacingReason.SIZED),
    ],
)
def test_an_order_names_what_puts_a_task_before_the_next(
    order: OrderStrategy, first: dict, second: dict, reason: PlacingReason
):
    """
    The first criterion the two differ by.
    """
    task, other = assessed(
        manifest_item("first", **first), manifest_item("second", **second)
    )

    assert (
        ORDER_BY_STRATEGY[order].placing_reason_of(task=task, others=(other,)) is reason
    )


@pytest.mark.parametrize("strategy", [OrderStrategy.BENEFIT, OrderStrategy.TODAY])
def test_work_waiting_on_a_task_is_named_when_it_decides(strategy: OrderStrategy):
    """
    Nothing else tells the two apart.
    """
    task, other = assessed(
        manifest_item("waited-on"),
        manifest_item("alone"),
        manifest_item("later", depends_on=["waited-on"]),
    )

    assert (
        ORDER_BY_STRATEGY[strategy].placing_reason_of(task=task, others=(other,))
        is PlacingReason.MORE_WAITING
    )


def test_a_task_without_another_is_the_only_choice():
    """
    Whatever the order.
    """
    [task] = assessed(manifest_item("alone"))

    assert {
        order.placing_reason_of(task=task, others=())
        for order in ORDER_BY_STRATEGY.values()
    } == {PlacingReason.ONLY_CHOICE}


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


@pytest.mark.parametrize(("sizes", "tie_count"), [("SML", 0), ("SSM", 1), ("SSSMM", 4)])
def test_an_order_counts_the_pairs_it_cannot_tell_apart(sizes: str, tie_count: int):
    """
    Three equal tasks make three such pairs and two make one.
    """
    tasks = assessed(
        *(
            manifest_item(f"item-{number}", size=size)
            for number, size in enumerate(sizes)
        )
    )

    assert SmallestFirstOrder().count_ties(tasks=tasks) == tie_count
