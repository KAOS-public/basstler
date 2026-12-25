"""
Tests for :mod:`basstler.plan.deferred_dependencies`: the items a plan leaves depending
on a deferred item.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from basstler.plan.deferred_dependencies import (
    DeferredDependency,
    DeferredDependencyReport,
)
from basstler.plan.dependencies import ItemReference, PlanDirectory, PlanReference
from basstler.plan.model import ItemStatus, ManifestKey, PlanDocument, PlanManifest
from basstler.plan.structure import Plan
from basstler.text_file import TextFile

from basstler_testing.manifest_builders import manifest_item, minimal_plan
from basstler_testing.plan.other_repository_notes import (
    item_in_other_repository,
    plans_reading_other_repositories,
    publish_fixture_plans,
)
from basstler_testing.plan.deferred_plans import (
    DeferredDependencyPlan,
    DeferringPlanItem,
    WaitingPlanItem,
    deferred_dependency_plan_directory,
)

# %% the pairs a report names

DEFERRING = DeferredDependencyPlan.DEFERRING
"""
The plan whose save is reported on.
"""

WAITING = DeferredDependencyPlan.WAITING
"""
The other plan of the directory.
"""

PARKED_DEPENDENCIES = (
    DEFERRING.reference(item_identifier=DeferringPlanItem.GROUNDWORK),
    WAITING.reference(item_identifier=WaitingPlanItem.SHARED_BASE),
)
"""
What :attr:`DeferringPlanItem.PARKED` depends on, each as ``<plan-id>/<item-id>``.
"""


def test_a_report_names_each_item_depending_on_a_deferred_item():
    """
    The plan's own dependents come first, then other plans' dependents of its deferred
    items.
    """
    report = DeferredDependencyReport(
        plan=DEFERRING.plan, plan_directory=deferred_dependency_plan_directory()
    )

    assert report.deferred_dependencies == [
        DeferredDependency(
            dependent=DEFERRING.reference(
                item_identifier=DeferringPlanItem.WAITING_HERE
            ),
            deferred=DEFERRING.reference(item_identifier=DeferringPlanItem.PARKED),
            deferred_dependencies=PARKED_DEPENDENCIES,
        ),
        DeferredDependency(
            dependent=DEFERRING.reference(
                item_identifier=DeferringPlanItem.WAITING_ON_ELSEWHERE
            ),
            deferred=WAITING.reference(
                item_identifier=WaitingPlanItem.ELSEWHERE_PARKED
            ),
            deferred_dependencies=(),
        ),
        DeferredDependency(
            dependent=WAITING.reference(item_identifier=WaitingPlanItem.WAITING_THERE),
            deferred=DEFERRING.reference(item_identifier=DeferringPlanItem.PARKED),
            deferred_dependencies=PARKED_DEPENDENCIES,
        ),
    ]


def test_a_report_without_the_plans_directory_names_only_the_plan_s_own_items():
    """
    Without the other plans, neither a deferred item of theirs nor their items are
    known.
    """
    report = DeferredDependencyReport(plan=DEFERRING.plan)

    assert report.deferred_dependencies == [
        DeferredDependency(
            dependent=DEFERRING.reference(
                item_identifier=DeferringPlanItem.WAITING_HERE
            ),
            deferred=DEFERRING.reference(item_identifier=DeferringPlanItem.PARKED),
            deferred_dependencies=PARKED_DEPENDENCIES,
        ),
    ]


def test_a_report_on_a_plan_whose_items_depend_on_nothing_deferred_names_nothing():
    """
    An item depending only on items that are not deferred is no pair.
    """
    plan = DEFERRING.plan
    plan.items = [
        item
        for item in plan.items
        if item.identifier
        in (DeferringPlanItem.GROUNDWORK, DeferringPlanItem.UNAFFECTED)
    ]

    assert DeferredDependencyReport(plan=plan).deferred_dependencies == []


# %% a dependency on a whole plan


WHOLE_PLAN_DEPENDENT = "waiting-on-the-whole-plan"
"""
An item of the waiting plan depending on every item of the deferring plan.
"""


def plan_directory_with_a_whole_plan_dependent(
    directory: Path, defer_every_item: bool
) -> PlanDirectory:
    """
    Copy both plans into *directory*, adding :data:`WHOLE_PLAN_DEPENDENT` to the waiting
    plan.

    :param directory: Where the copies go.
    :param defer_every_item: Whether every item of the deferring plan is deferred.
    :return: The copied plans.
    """
    for plan_id in DeferredDependencyPlan:
        manifest = PlanManifest.from_file(path=plan_id.manifest)
        items = manifest.content[ManifestKey.ITEMS.key]
        if plan_id is WAITING:
            items.append(
                manifest_item(
                    WHOLE_PLAN_DEPENDENT,
                    depends_on=[PlanReference(plan_id=DEFERRING).text],
                )
            )
        if plan_id is DEFERRING and defer_every_item:
            for item in items:
                item[ManifestKey.STATUS.key] = ItemStatus.DEFERRED.value
        (directory / plan_id).mkdir()
        manifest.write(path=directory / plan_id / PlanDocument.MANIFEST)
    return PlanDirectory(directory=directory)


def test_a_report_leaves_out_an_item_depending_on_a_plan_not_wholly_deferred(
    tmp_path,
):
    """
    A plan whose items are not all deferred still lands, so depending on it waits on
    nothing deferred.
    """
    directory = plan_directory_with_a_whole_plan_dependent(tmp_path, False)
    waiting = directory.plan(plan_id=WAITING)
    waiting.items = [waiting.items_by_identifier[WHOLE_PLAN_DEPENDENT]]

    assert (
        DeferredDependencyReport(
            plan=waiting, plan_directory=directory
        ).dependents_in_plan
        == []
    )


def test_a_report_on_a_plan_not_wholly_deferred_leaves_out_its_whole_plan_dependents(
    tmp_path,
):
    """
    Of the other plans' items, only those naming a deferred item of the plan wait on it.
    """
    directory = plan_directory_with_a_whole_plan_dependent(tmp_path, False)
    report = DeferredDependencyReport(
        plan=directory.plan(plan_id=DEFERRING), plan_directory=directory
    )

    assert [pair.dependent for pair in report.dependents_in_other_plans] == [
        WAITING.reference(item_identifier=WaitingPlanItem.WAITING_THERE)
    ]


def test_a_report_names_an_item_depending_on_a_deferred_plan(tmp_path):
    """
    Depending on a plan whose every item is deferred is depending on each of them.
    """
    directory = plan_directory_with_a_whole_plan_dependent(tmp_path, True)
    deferred_plan = directory.plan(plan_id=DEFERRING)
    waiting = directory.plan(plan_id=WAITING)
    waiting.items = [waiting.items_by_identifier[WHOLE_PLAN_DEPENDENT]]

    assert DeferredDependencyReport(
        plan=waiting, plan_directory=directory
    ).dependents_in_plan == [
        DeferredDependency.from_deferred_item(
            dependent=WAITING.reference(item_identifier=WHOLE_PLAN_DEPENDENT),
            deferred_item=item,
            plan=deferred_plan,
        )
        for item in deferred_plan.items
    ]


def test_a_report_names_another_plan_s_item_depending_on_the_deferred_plan(
    tmp_path,
):
    """
    Another plan's item depending on every item of a deferred plan depends on each of
    them.
    """
    directory = plan_directory_with_a_whole_plan_dependent(tmp_path, True)
    deferred_plan = directory.plan(plan_id=DEFERRING)
    report = DeferredDependencyReport(plan=deferred_plan, plan_directory=directory)

    assert [
        (pair.dependent, pair.deferred)
        for pair in report.dependents_in_other_plans
        if pair.dependent == WAITING.reference(item_identifier=WHOLE_PLAN_DEPENDENT)
    ] == [
        (
            WAITING.reference(item_identifier=WHOLE_PLAN_DEPENDENT),
            DEFERRING.reference(item_identifier=item.identifier),
        )
        for item in deferred_plan.items
    ]


# %% how a pair reads


def test_a_pair_names_the_deferred_item_as_the_dependent_s_manifest_writes_it():
    """
    Within the dependent's own plan an item is its bare id; in another plan it is
    ``<plan-id>/<item-id>``.
    """
    pair = DeferredDependency(
        dependent=WAITING.reference(item_identifier=WaitingPlanItem.WAITING_THERE),
        deferred=DEFERRING.reference(item_identifier=DeferringPlanItem.PARKED),
        deferred_dependencies=PARKED_DEPENDENCIES,
    )

    assert pair.text == (
        f"{WAITING}/{WaitingPlanItem.WAITING_THERE} depends on "
        f"{DEFERRING}/{DeferringPlanItem.PARKED}, which is deferred and depends on "
        f"{DEFERRING}/{DeferringPlanItem.GROUNDWORK}, {WaitingPlanItem.SHARED_BASE}"
    )


def test_a_pair_whose_deferred_item_depends_on_nothing_says_so():
    """
    A deferred item with no dependencies of its own leaves nothing to depend on instead.
    """
    pair = DeferredDependency(
        dependent=DEFERRING.reference(item_identifier=DeferringPlanItem.WAITING_HERE),
        deferred=DEFERRING.reference(item_identifier=DeferringPlanItem.PARKED),
        deferred_dependencies=(),
    )

    assert pair.text == (
        f"{DEFERRING}/{DeferringPlanItem.WAITING_HERE} depends on "
        f"{DeferringPlanItem.PARKED}, which is deferred and depends on nothing"
    )


# %% writing a reference for a plan's manifest


def test_a_reference_into_the_writing_plan_is_written_bare():
    """
    A manifest names an item of its own plan by its bare id.
    """
    reference = DEFERRING.reference(item_identifier=DeferringPlanItem.PARKED)

    assert reference.written_in(plan_id=DEFERRING) == ItemReference(
        item_identifier=DeferringPlanItem.PARKED
    )


def test_a_reference_into_another_plan_keeps_its_plan():
    """
    A manifest names an item of another plan as ``<plan-id>/<item-id>``.
    """
    reference = DEFERRING.reference(item_identifier=DeferringPlanItem.PARKED)

    assert reference.written_in(plan_id=WAITING) == reference


def test_a_bare_reference_is_placed_in_the_plan_that_wrote_it():
    """
    A bare entry names an item of the plan whose manifest wrote it.
    """
    reference = ItemReference(item_identifier=DeferringPlanItem.PARKED)

    assert reference.qualified_in(plan_id=DEFERRING) == DEFERRING.reference(
        item_identifier=DeferringPlanItem.PARKED
    )


# %% deferred items of another repository's notes


def test_a_report_names_a_deferred_item_of_another_repository_with_its_repository(
    tmp_path: Path,
):
    """
    The deferred item and what it depends on are named in the other repository's notes,
    where its manifest writes them.
    """
    publish_fixture_plans(
        tmp_path / "remotes",
        {
            plan.value: yaml.safe_load(TextFile(path=plan.manifest).read())
            for plan in DeferredDependencyPlan
        },
    )
    deferred = item_in_other_repository(DeferringPlanItem.PARKED, DEFERRING)
    plan = Plan.from_mapping(
        data=minimal_plan(items=[manifest_item("a", depends_on=[deferred.text])])
    )

    report = DeferredDependencyReport(
        plan=plan,
        plan_directory=plans_reading_other_repositories(
            tmp_path / "remotes", tmp_path / "scratch"
        ),
    )

    assert report.deferred_dependencies == [
        DeferredDependency(
            dependent=ItemReference(item_identifier="a", plan_id=plan.id),
            deferred=deferred,
            deferred_dependencies=tuple(
                reference.in_notes_of(notes_repository=deferred.notes_repository)
                for reference in PARKED_DEPENDENCIES
            ),
        )
    ]
