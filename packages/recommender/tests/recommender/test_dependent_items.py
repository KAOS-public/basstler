"""
Tests for basstler.recommender.dependent_items: how many committed items wait on an
item, which is its leverage.
"""

from __future__ import annotations

import pytest

from basstler.github.pull_request_state import LiveState
from basstler.github.repository import PullRequestReference, Repository
from basstler.plan.dependencies import DependencyResolver, PlanDirectory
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

from .ranked_work_builders import open_pull_request_on, resolved_plan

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


def freed_counts(*plans: DependencyResolver) -> dict[str, int]:
    """
    :param plans: The plans of one repository.
    :return: How many items could start once an item of the first plan lands, by that
        item.
    """
    dependents = DependentItems.from_plans(plans=plans)
    return {
        item.identifier: dependents.count_items_freed_by(plan=plans[0].plan, item=item)
        for item in plans[0].plan.items
    }


@pytest.mark.parametrize(
    ("waiting_item", "freed_count"),
    [
        pytest.param({"depends_on": ["a"]}, 1, id="on nothing else"),
        pytest.param({"depends_on": ["a", "a"]}, 1, id="twice on the same item"),
        pytest.param({"depends_on": ["a", "landed"]}, 1, id="on one that landed too"),
        pytest.param({"depends_on": ["a", "other"]}, 0, id="on one still open too"),
        pytest.param({"depends_on": ["other"]}, 0, id="only on another"),
        pytest.param({"depends_on": ["a", "mistyped"]}, 0, id="on nothing known too"),
        pytest.param(
            {"depends_on": ["a"], "blockers": ["Which one?"]}, 0, id="on an answer too"
        ),
        pytest.param(
            {"depends_on": ["a"], "status": ItemStatus.IN_PROGRESS.value},
            0,
            id="already started",
        ),
        pytest.param(
            {"depends_on": ["a"], "status": ItemStatus.DEFERRED.value}, 0, id="put off"
        ),
        pytest.param(
            {"depends_on": ["a"], "status": ItemStatus.DONE.value}, 0, id="landed"
        ),
    ],
)
def test_an_item_frees_those_that_wait_on_nothing_else(waiting_item, freed_count):
    """
    ``waiting`` could start the moment ``a`` lands, or not.
    """
    plan = resolved_plan(
        manifest_item("a"),
        manifest_item("other"),
        manifest_item("landed", status=ItemStatus.DONE.value),
        manifest_item("waiting", **waiting_item),
    )
    assert freed_counts(plan)["a"] == freed_count


def test_an_item_waiting_through_another_is_not_freed():
    """
    ``c`` waits on ``b``, which only starts once ``a`` landed.
    """
    assert freed_counts(chain_of_three()) == {"a": 1, "b": 1, "c": 0}


def test_items_waiting_on_each_other_in_a_circle_are_each_counted_once():
    """
    Each of the two is all the other one waits on.
    """
    plan = resolved_plan(
        manifest_item("a", depends_on=["b"]), manifest_item("b", depends_on=["a"])
    )
    assert freed_counts(plan) == {"a": 1, "b": 1}


@pytest.mark.parametrize("base", ["main", "a"])
def test_an_item_with_an_open_pull_request_is_not_freed(base):
    """
    It has started already, on its own or stacked on ``a``, whatever its status says.
    """
    plan = resolved_plan(
        manifest_item("a", pull_request_number=1),
        manifest_item("b", pull_request_number=2, depends_on=["a"]),
    )
    open_pull_request_on(plan.plan.items_by_identifier["a"], base="main", draft=True)
    open_pull_request_on(plan.plan.items_by_identifier["b"], base=base)
    assert freed_counts(plan)["a"] == 0


@pytest.mark.parametrize(("draft", "freed_count"), [(False, 1), (True, 0)])
def test_an_item_is_freed_once_its_other_dependency_is_ready_to_build_on(
    draft, freed_count
):
    """
    ``other`` is ready to build on once its pull request is out of draft.
    """
    plan = resolved_plan(
        manifest_item("a"),
        manifest_item("other", pull_request_number=1),
        manifest_item("waiting", depends_on=["a", "other"]),
    )
    open_pull_request_on(plan.plan.items_by_identifier["other"], draft=draft)
    assert freed_counts(plan)["a"] == freed_count


def test_an_item_that_is_ready_to_build_on_frees_nothing():
    """
    ``a`` is out of draft, so ``waiting`` can start already.
    """
    plan = resolved_plan(
        manifest_item("a", pull_request_number=1),
        manifest_item("waiting", depends_on=["a"]),
    )
    open_pull_request_on(plan.plan.items_by_identifier["a"])
    assert freed_counts(plan)["a"] == 0


def separately_read_plans(
    *depends_on: str, plan_id: FixturePlanId
) -> tuple[DependencyResolver, DependencyResolver]:
    """
    :param depends_on: What an item of the second plan depends on.
    :param plan_id: The fixture's plan to read as the first.
    :return: Two plans that hold no object in common, as a site build reads them.
    """
    own_directory, other_directory = (
        PlanDirectory(directory=DatasetLocation.PLANS.value) for _ in range(2)
    )
    return (
        DependencyResolver(
            plan=own_directory.plan(plan_id=plan_id), plan_directory=own_directory
        ),
        resolved_plan(
            manifest_item("waiting", depends_on=list(depends_on)),
            plan_directory=other_directory,
        ),
    )


@pytest.mark.parametrize(
    ("other_dependencies", "freed_count"),
    [([], 1), ([ForeignItemId.DONE], 1), ([ForeignItemId.DRAFT], 0)],
)
def test_an_item_frees_those_of_another_plan(other_dependencies, freed_count):
    """
    The item of the second plan depends on others of the first plan besides.
    """
    plans = separately_read_plans(
        *map(foreign_reference, [ForeignItemId.NOT_STARTED, *other_dependencies]),
        plan_id=FixturePlanId.OTHER,
    )
    assert freed_counts(*plans)[ForeignItemId.NOT_STARTED] == freed_count


@pytest.mark.parametrize(
    ("status_beside", "freed_count"),
    [(ItemStatus.DONE, 1), (ItemStatus.DEFERRED, 1), (ItemStatus.NOT_STARTED, 0)],
)
def test_the_last_open_item_of_a_plan_frees_those_waiting_on_the_whole_plan(
    status_beside, freed_count
):
    """
    A deferred item is none the plan still means to deliver.
    """
    experiment, waiting = separately_read_plans(
        whole_plan_reference(), plan_id=FixturePlanId.EXPERIMENT
    )
    named = waiting.plan_directory.plan(plan_id=FixturePlanId.EXPERIMENT)
    for plan in (experiment.plan, named):
        plan.items_by_identifier[ForeignItemId.TRIAL_DONE].status = status_beside
    assert (
        freed_counts(experiment, waiting)[ForeignItemId.TRIAL_NOT_STARTED]
        == freed_count
    )


def test_an_item_of_a_handed_over_plan_is_not_freed():
    """
    Its receiver starts it, not the owner.
    """
    other, waiting = separately_read_plans(
        foreign_reference(ForeignItemId.NOT_STARTED), plan_id=FixturePlanId.OTHER
    )
    waiting.plan.handover_record = HandoverRecord(receiver_login="receiver")
    assert freed_counts(other, waiting)[ForeignItemId.NOT_STARTED] == 0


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


# %% pull requests stacked on another


def plan_of_open_pull_requests(
    *, base_branches: dict[str, str], dependencies: dict[str, list[str]] | None = None
) -> DependencyResolver:
    """
    :param base_branches: The branch each item's pull request merges into, by the item,
        whose own branch is named after it.
    :param dependencies: What some of the items' ``depends_on`` name.
    :return: A plan of items that each have an open pull request.
    """
    resolver = resolved_plan(
        *(
            manifest_item(
                identifier,
                pull_request_number=number,
                depends_on=(dependencies or {}).get(identifier),
            )
            for number, identifier in enumerate(base_branches, start=1)
        )
    )
    for item in resolver.plan.items:
        open_pull_request_on(item, base=base_branches[item.identifier])
    return resolver


def waiting_counts(resolver: DependencyResolver) -> dict[str, int]:
    """
    :param resolver: A plan.
    :return: How many committed items wait on each of its items.
    """
    dependents = DependentItems.from_plans(plans=[resolver])
    return {
        item.identifier: dependents.count_committed_items_waiting_on(
            plan=resolver.plan, item=item
        )
        for item in resolver.plan.items
    }


@pytest.mark.parametrize(
    ("base_branches", "dependencies", "expected_counts"),
    [
        pytest.param(
            {"a": "main", "b": "a", "c": "b"},
            {},
            {"a": 2, "b": 1, "c": 0},
            id="a stack of three",
        ),
        pytest.param(
            {"a": "main", "b": "a"},
            {"b": ["a"]},
            {"a": 1, "b": 0},
            id="stacked on the item it also depends on",
        ),
        pytest.param({"a": "b", "b": "a"}, {}, {"a": 1, "b": 1}, id="a circle"),
    ],
)
def test_an_item_waits_on_those_its_pull_request_is_stacked_on(
    base_branches, dependencies, expected_counts
):
    """
    Each waiting item counts once, however many ways it waits.
    """
    plan = plan_of_open_pull_requests(
        base_branches=base_branches, dependencies=dependencies
    )
    assert waiting_counts(plan) == expected_counts


@pytest.mark.parametrize("base_state", [LiveState.MERGED, LiveState.CLOSED_UNMERGED])
def test_a_pull_request_that_is_not_open_holds_up_none_stacked_on_it(base_state):
    """
    ``b`` still names the branch of ``a`` as its base.
    """
    plan = plan_of_open_pull_requests(base_branches={"a": "main", "b": "a"})
    plan.plan.items_by_identifier["a"].live_state = base_state
    assert waiting_counts(plan) == {"a": 0, "b": 0}


def test_a_branch_of_the_same_name_in_another_repository_is_not_the_base():
    """
    ``b`` merges into a branch named ``a`` of its own repository.
    """
    plan = plan_of_open_pull_requests(base_branches={"a": "main", "b": "a"})
    plan.plan.items_by_identifier["b"].pull_request_reference = PullRequestReference(
        repository=Repository(owner="owner", name="another"), number=2
    )
    assert waiting_counts(plan) == {"a": 0, "b": 0}


def test_a_forks_branch_named_like_the_default_branch_is_not_the_base():
    """
    ``a`` comes from the ``main`` of a fork, ``b`` merges into the repository's own.
    """
    plan = resolved_plan(
        manifest_item("a", branch="main", pull_request_number=1),
        manifest_item("b", pull_request_number=2),
    )
    for item in plan.plan.items:
        open_pull_request_on(item, base="main", merges_into_default_branch=True)
    assert waiting_counts(plan) == {"a": 0, "b": 0}


def test_a_forks_branch_named_like_another_base_is_not_the_base():
    """
    ``a`` comes from the ``develop`` of a fork, ``b`` merges into the repository's own.
    """
    plan = resolved_plan(
        manifest_item("a", branch="develop", pull_request_number=1),
        manifest_item("b", pull_request_number=2),
    )
    a, b = plan.plan.items
    open_pull_request_on(
        a, base="main", head_repository=Repository(owner="contributor", name="repo")
    )
    open_pull_request_on(b, base="develop", merges_into_default_branch=False)
    assert waiting_counts(plan) == {"a": 0, "b": 0}


def test_a_branch_whose_fork_was_deleted_counts_as_the_base_it_is_named_like():
    """
    With its fork deleted, GitHub no longer names the repository ``a`` comes from, so it
    is taken to come from the one ``b`` merges into.
    """
    plan = resolved_plan(
        manifest_item("a", branch="develop", pull_request_number=1),
        manifest_item("b", pull_request_number=2),
    )
    a, b = plan.plan.items
    open_pull_request_on(a, base="main", head_repository=None)
    open_pull_request_on(b, base="develop", merges_into_default_branch=False)
    assert waiting_counts(plan) == {"a": 1, "b": 0}


@pytest.mark.parametrize(
    ("status", "waiting_count"), [(ItemStatus.IN_PROGRESS, 2), (ItemStatus.DEFERRED, 1)]
)
def test_an_item_set_aside_in_a_plan_not_given_does_not_count_as_waiting(
    status, waiting_count
):
    """
    ``c`` waits on ``a`` through an item stacked on it, whose plan is only depended on.
    """
    between = resolved_plan(
        manifest_item("b", pull_request_number=2, status=status.value),
        id=FixturePlanId.OTHER.value,
    ).plan
    open_pull_request_on(between.items[0], base="a")
    plan = resolved_plan(
        manifest_item("a", pull_request_number=1),
        manifest_item("c", depends_on=[f"{between.id}/b"]),
        plan_directory=PlanDirectory(
            directory=DatasetLocation.PLANS.value, plans_by_id={between.id: between}
        ),
    )
    open_pull_request_on(plan.plan.items_by_identifier["a"], base="main")
    assert waiting_counts(plan) == {"a": waiting_count, "c": 0}
