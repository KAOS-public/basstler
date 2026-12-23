"""
Tests for basstler.recommender.dependent_items: how many committed items wait on an
item, which is its leverage.
"""

from __future__ import annotations

import pytest

from basstler.github.pull_request_state import LiveState
from basstler.plan.dependencies import (
    DependencyResolver,
    ItemReference,
    PlanDirectory,
    UnresolvedDependency,
)
from basstler.plan.model import HandoverRecord, ItemStatus
from basstler.recommender.dependent_items import DependentItems

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.fixture_plans import (
    FixturePlanId,
    ForeignItemId,
    foreign_reference,
    whole_plan_reference,
)
from basstler_testing.manifest_builders import manifest_item

from .ranked_work_builders import resolved_plan

# %% within one plan


def chain_of_three(last_status: ItemStatus = ItemStatus.NOT_STARTED):
    """
    :param last_status: The status of the last item of the chain.
    :return: A plan whose ``c`` depends on ``b``, which depends on ``a``.
    """
    return resolved_plan(
        manifest_item("a"),
        manifest_item("b", depends_on=["a"]),
        manifest_item("c", depends_on=["b"], status=last_status.value),
    )


@pytest.mark.parametrize(
    ("item_identifier", "waiting_count"), [("a", 2), ("b", 1), ("c", 0)]
)
def test_items_wait_on_an_item_directly_and_through_other_items(
    item_identifier, waiting_count
):
    """
    ``c`` waits on ``a`` through ``b``.
    """
    plan = chain_of_three()
    dependents = DependentItems.from_plans(plans=[plan])
    item = plan.plan.items_by_identifier[item_identifier]
    assert (
        dependents.count_committed_items_waiting_on(plan=plan.plan, item=item)
        == waiting_count
    )


@pytest.mark.parametrize(
    ("last_status", "waiting_count"),
    [
        (ItemStatus.NOT_STARTED, 2),
        (ItemStatus.IN_PROGRESS, 2),
        (ItemStatus.BLOCKED, 2),
        (ItemStatus.DEFERRED, 1),
        (ItemStatus.DONE, 1),
    ],
)
def test_only_an_item_still_to_be_done_counts_as_waiting(last_status, waiting_count):
    """
    Of the two items behind ``a``, the last counts unless it landed or was set aside.
    """
    plan = chain_of_three(last_status)
    dependents = DependentItems.from_plans(plans=[plan])
    first = plan.plan.items_by_identifier["a"]
    assert (
        dependents.count_committed_items_waiting_on(plan=plan.plan, item=first)
        == waiting_count
    )


def test_an_item_whose_pull_request_merged_does_not_count_as_waiting():
    """
    A merged pull request lands the item whatever its manifest status says.
    """
    plan = chain_of_three()
    plan.plan.items_by_identifier["c"].live_state = LiveState.MERGED
    dependents = DependentItems.from_plans(plans=[plan])
    first = plan.plan.items_by_identifier["a"]
    assert dependents.count_committed_items_waiting_on(plan=plan.plan, item=first) == 1


# %% what an item frees once it lands


def freed_names(dependents: DependentItems, landing_identifiers: set[str]) -> set[str]:
    """
    :param dependents: The graph over one plan.
    :param landing_identifiers: Items of the plan that land.
    :return: The items of the plan left with nothing to wait for.
    """
    landing = frozenset(
        index
        for reference, index in dependents.node_indices_by_reference.items()
        if reference.item_identifier in landing_identifiers
    )
    return {
        dependents.graph[index].item.identifier
        for index in dependents.freed_node_indices(landing=landing)
    }


@pytest.mark.parametrize(
    ("landing_identifiers", "freed"),
    [
        ({"a"}, {"on-a", "on-a-and-landed"}),
        ({"other"}, set()),
        ({"a", "other"}, {"on-a", "on-a-and-landed", "on-both"}),
    ],
)
def test_an_item_is_freed_once_everything_it_waits_on_landed(
    landing_identifiers, freed
):
    """
    Two more items wait on ``a``: one through another item, one on an answer besides.
    """
    plan = resolved_plan(
        manifest_item("a"),
        manifest_item("other"),
        manifest_item("landed", status=ItemStatus.DONE.value),
        manifest_item("on-a", depends_on=["a"]),
        manifest_item("on-a-and-landed", depends_on=["a", "landed"]),
        manifest_item("on-both", depends_on=["a", "other"]),
        manifest_item("through-another", depends_on=["on-a"]),
        manifest_item("on-an-answer", depends_on=["a"], blockers=["Which one?"]),
        manifest_item("put-off", depends_on=["a"], status=ItemStatus.DEFERRED.value),
    )
    dependents = DependentItems.from_plans(plans=[plan])
    assert freed_names(dependents, landing_identifiers) == freed


def test_the_count_of_freed_items_leaves_out_those_that_wait_on_more():
    """
    Two items wait on ``a``, the last one also on ``b``.
    """
    plan = resolved_plan(
        manifest_item("a"),
        manifest_item("b", depends_on=["a"]),
        manifest_item("c", depends_on=["a", "b"]),
    )
    dependents = DependentItems.from_plans(plans=[plan])
    first = plan.plan.items_by_identifier["a"]
    assert dependents.count_committed_items_waiting_on(plan=plan.plan, item=first) == 2
    assert dependents.count_items_freed_by(plan=plan.plan, item=first) == 1


# %% across plans


def test_an_item_of_another_plan_counts_as_waiting():
    """
    The plan under test's item depends on an item of the fixture's other plan.
    """
    plan_directory = PlanDirectory(directory=DatasetLocation.PLANS.value)
    other_plan = DependencyResolver(
        plan=plan_directory.plan(plan_id=FixturePlanId.OTHER),
        plan_directory=plan_directory,
    )
    depending_plan = resolved_plan(
        manifest_item("a", depends_on=[foreign_reference(ForeignItemId.NOT_STARTED)]),
        plan_directory=plan_directory,
    )
    dependents = DependentItems.from_plans(plans=[other_plan, depending_plan])
    depended_on = other_plan.plan.items_by_identifier[ForeignItemId.NOT_STARTED]
    assert (
        dependents.count_committed_items_waiting_on(
            plan=other_plan.plan, item=depended_on
        )
        == 1
    )


def test_an_item_of_a_handed_over_plan_does_not_count_as_waiting():
    """
    The plan depending on the fixture's other plan was handed over, so its receiver
    waits, not its owner.
    """
    plan_directory = PlanDirectory(directory=DatasetLocation.PLANS.value)
    other_plan = DependencyResolver(
        plan=plan_directory.plan(plan_id=FixturePlanId.OTHER),
        plan_directory=plan_directory,
    )
    depending_plan = resolved_plan(
        manifest_item("a", depends_on=[foreign_reference(ForeignItemId.NOT_STARTED)]),
        plan_directory=plan_directory,
    )
    depending_plan.plan.handover_record = HandoverRecord(receiver_login="receiver")
    dependents = DependentItems.from_plans(plans=[other_plan, depending_plan])
    depended_on = other_plan.plan.items_by_identifier[ForeignItemId.NOT_STARTED]
    assert (
        dependents.count_committed_items_waiting_on(
            plan=other_plan.plan, item=depended_on
        )
        == 0
    )


@pytest.mark.parametrize(
    "item_identifier", [ForeignItemId.TRIAL_DONE, ForeignItemId.TRIAL_NOT_STARTED]
)
def test_an_item_depending_on_a_whole_plan_waits_on_every_item_of_it(
    item_identifier: ForeignItemId,
):
    """
    The plan under test's item depends on the whole of the fixture's experiment plan.
    """
    plan_directory = PlanDirectory(directory=DatasetLocation.PLANS.value)
    experiment_plan = DependencyResolver(
        plan=plan_directory.plan(plan_id=FixturePlanId.EXPERIMENT),
        plan_directory=plan_directory,
    )
    depending_plan = resolved_plan(
        manifest_item("a", depends_on=[whole_plan_reference()]),
        plan_directory=plan_directory,
    )
    dependents = DependentItems.from_plans(plans=[experiment_plan, depending_plan])
    depended_on = experiment_plan.plan.items_by_identifier[item_identifier]
    assert (
        dependents.count_committed_items_waiting_on(
            plan=experiment_plan.plan, item=depended_on
        )
        == 1
    )


# %% entries naming no item


def test_an_entry_naming_nothing_is_kept_beside_the_items():
    """
    A mistyped entry holds its item for as long as nobody corrects it.
    """
    plan = resolved_plan(manifest_item("a", depends_on=["mistyped"]))
    dependents = DependentItems.from_plans(plans=[plan])
    [awaited_index] = dependents.itemless_node_indices_by_reference.values()
    [waiting] = dependents.graph.predecessors(awaited_index)
    assert waiting.item is plan.plan.items_by_identifier["a"]
    assert dependents.graph[awaited_index] == UnresolvedDependency(
        reference=ItemReference(item_identifier="mistyped", plan_id=plan.plan.id)
    )
