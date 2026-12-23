"""
Tests for moving an item from one plan into another.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from basstler.exit_codes import ManifestToolsExitCode
from basstler.plan.dependencies import ItemReference
from basstler.plan.handover import PlanHandover
from basstler.plan.item_bootstrap.vocabulary import PlanItemBootstrapExitCode
from basstler.plan.model import ManifestKey, PlanDocument, PlanItem, PlanManifest

from basstler_testing.plan.handover import HandedOverPlan, plan_named
from basstler_testing.scratch_repository import ScratchRepository
from basstler_testing.script_runner import PythonModuleRunner
from .bootstrap_scenario import BOOTSTRAP_MODULE

MOVED_ITEM = "base-layer"
"""
The underway item of :attr:`HandedOverPlan.UPSTREAM`, on a branch of its own, which an
item of each plan depends on.
"""

DEPENDENT_LEFT_BEHIND = "top-layer"
"""
The item of :attr:`HandedOverPlan.UPSTREAM` depending on :data:`MOVED_ITEM`.
"""

DEPENDENT_JOINED = "uses-base"
"""
The item of :attr:`HandedOverPlan.DOWNSTREAM` depending on :data:`MOVED_ITEM`.
"""

# %% moving the item


def move_downstream(
    repository: ScratchRepository, *, moved: PlanItem, track: str | None = None
) -> subprocess.CompletedProcess[str]:
    """
    Move an item of :attr:`HandedOverPlan.UPSTREAM` into
    :attr:`HandedOverPlan.DOWNSTREAM`, whose track has the same id.

    :param repository: A clone whose notes branch holds both plans.
    :param moved: The item to move.
    :param track: The track to put it on, the one it is on if ``None``.
    :return: The finished command.
    """
    return PythonModuleRunner(
        project_root=repository.project_root, module_name=BOOTSTRAP_MODULE
    ).run(
        "move",
        "--plan",
        HandedOverPlan.UPSTREAM.value,
        "--item",
        moved.identifier,
        "--to-plan",
        HandedOverPlan.DOWNSTREAM.value,
        "--track",
        track or moved.content[ManifestKey.TRACK.key],
    )


def published_items_by_plan(
    repository: ScratchRepository, *, checkout_directory: Path
) -> dict[HandedOverPlan, dict[str, PlanItem]]:
    """
    :param repository: A clone whose notes branch holds both plans.
    :param checkout_directory: Where to check its notes branch out.
    :return: Each plan's items as the branch holds them, by their ids.
    """
    checkout = repository.clone_notes_branch(destination=checkout_directory)
    return {
        plan: {
            item.identifier: item
            for item in PlanManifest.from_file(
                path=checkout
                / PlanDocument.MANIFEST.path_within_notes_branch(plan_identifier=plan)
            ).items
        }
        for plan in HandedOverPlan
    }


def test_an_underway_item_moves_into_another_plan_as_it_is(
    exporting_repository: ScratchRepository,
    dataset_handover: PlanHandover,
    tmp_path: Path,
):
    """
    The item leaves its plan and is in the other one with its branch, pull request and
    everything else recorded on it.
    """
    moved = plan_named(dataset_handover, HandedOverPlan.UPSTREAM).manifest.item_named(
        identifier=MOVED_ITEM
    )

    result = move_downstream(exporting_repository, moved=moved)

    assert result.returncode == PlanItemBootstrapExitCode.SUCCESS, result.stderr
    published = published_items_by_plan(
        exporting_repository, checkout_directory=tmp_path / "published"
    )
    assert set(published[HandedOverPlan.UPSTREAM]) == {DEPENDENT_LEFT_BEHIND}
    assert published[HandedOverPlan.DOWNSTREAM][MOVED_ITEM].content == moved.content


def test_the_items_depending_on_a_moved_item_name_it_in_its_new_plan(
    exporting_repository: ScratchRepository,
    dataset_handover: PlanHandover,
    tmp_path: Path,
):
    """
    An item left behind names the moved one with its new plan, and an item of that plan
    by its bare id.
    """
    moved = plan_named(dataset_handover, HandedOverPlan.UPSTREAM).manifest.item_named(
        identifier=MOVED_ITEM
    )

    result = move_downstream(exporting_repository, moved=moved)

    assert result.returncode == PlanItemBootstrapExitCode.SUCCESS, result.stderr
    published = published_items_by_plan(
        exporting_repository, checkout_directory=tmp_path / "published"
    )
    left_behind = published[HandedOverPlan.UPSTREAM][DEPENDENT_LEFT_BEHIND]
    joined = published[HandedOverPlan.DOWNSTREAM][DEPENDENT_JOINED]
    assert left_behind.content[ManifestKey.DEPENDS_ON.key] == [
        ItemReference(
            item_identifier=MOVED_ITEM, plan_id=HandedOverPlan.DOWNSTREAM.value
        ).text
    ]
    assert joined.content[ManifestKey.DEPENDS_ON.key] == [MOVED_ITEM]


def test_a_refused_move_leaves_every_plan_as_it_was(
    exporting_repository: ScratchRepository,
    dataset_handover: PlanHandover,
    tmp_path: Path,
):
    """
    A move that breaks a rule of a save ends with that rule's status and pushes nothing.
    """
    upstream = plan_named(dataset_handover, HandedOverPlan.UPSTREAM).manifest
    downstream = plan_named(dataset_handover, HandedOverPlan.DOWNSTREAM).manifest

    result = move_downstream(
        exporting_repository,
        moved=upstream.item_named(identifier=MOVED_ITEM),
        track="no-such-track",
    )

    assert result.returncode == ManifestToolsExitCode.INVALID_MANIFEST, result.stderr
    published = published_items_by_plan(
        exporting_repository, checkout_directory=tmp_path / "published"
    )
    assert published == {
        HandedOverPlan.UPSTREAM: {item.identifier: item for item in upstream.items},
        HandedOverPlan.DOWNSTREAM: {item.identifier: item for item in downstream.items},
    }
