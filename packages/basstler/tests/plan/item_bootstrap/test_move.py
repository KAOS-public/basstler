"""
Tests for moving an item from one plan into another.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from basstler.exit_codes import ManifestToolsExitCode
from basstler.github.pull_request_state import PullRequestRecord
from basstler.github.repository import PullRequestReference
from basstler.plan.dependencies import ItemReference
from basstler.personal_notes.exceptions import (
    NotesPushRejectedError,
    NotesRepositoryNotReachedError,
)
from basstler.plan.handover import PlanHandover
from basstler.plan.item_bootstrap.move import ItemMove
from basstler.plan.item_bootstrap.vocabulary import PlanItemBootstrapExitCode
from basstler.plan.model import (
    ItemStatus,
    ManifestKey,
    PlanDocument,
    PlanItem,
    PlanManifest,
)
from basstler.plan_site import build_start

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.plan.handover import (
    HandedOverPlan,
    plan_named,
    plans_repository,
)
from basstler_testing.recorded_pull_requests import RecordedPullRequestSource
from basstler_testing.scratch_repository import GitHook, ScratchRepository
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


def test_a_move_starts_the_plan_site_build(
    exporting_repository: ScratchRepository, dataset_handover: PlanHandover
):
    """
    The move prints what the command starting the build answers for this repository.
    """
    moved = plan_named(dataset_handover, HandedOverPlan.UPSTREAM).manifest.item_named(
        identifier=MOVED_ITEM
    )

    result = move_downstream(exporting_repository, moved=moved)

    build_answer = PythonModuleRunner(
        project_root=exporting_repository.project_root,
        module_name=build_start.__name__,
    ).run()
    assert build_answer.stdout.strip() in result.stderr.splitlines()


# %% notes that cannot be written


def test_a_refused_push_ends_as_a_refused_save(
    exporting_repository: ScratchRepository, dataset_handover: PlanHandover
):
    """
    The refusal ends with the status a refused save of a recorded item ends with.
    """
    moved = plan_named(dataset_handover, HandedOverPlan.UPSTREAM).manifest.item_named(
        identifier=MOVED_ITEM
    )
    shutil.copy(
        DatasetLocation.MESSAGE_REFUSING_HOOK,
        exporting_repository.notes_remote_path / "hooks" / GitHook.PRE_RECEIVE,
    )

    result = move_downstream(exporting_repository, moved=moved)

    assert result.returncode == PlanItemBootstrapExitCode.PLAN_SAVE_REFUSED
    assert NotesPushRejectedError.__name__ not in result.stderr


def test_notes_out_of_reach_end_as_they_do_for_a_recorded_item(
    exporting_repository: ScratchRepository,
    dataset_handover: PlanHandover,
    tmp_path: Path,
):
    """
    The status is the one of a plan that cannot be read.
    """
    moved = plan_named(dataset_handover, HandedOverPlan.UPSTREAM).manifest.item_named(
        identifier=MOVED_ITEM
    )
    exporting_repository.resolve_notes_remote_to(remote=tmp_path / "nowhere.git")

    result = move_downstream(exporting_repository, moved=moved)

    assert result.returncode == PlanItemBootstrapExitCode.UNKNOWN_PLAN
    assert NotesRepositoryNotReachedError.__name__ not in result.stderr


# %% another writer in between


@dataclass(kw_only=True)
class EditWhilePullRequestsAreRead(RecordedPullRequestSource):
    """
    A pull request source at whose first read another writer saves a plan.
    """

    repository: ScratchRepository
    """
    The clone whose notes branch the other writer pushes to.
    """

    manifest: PlanManifest
    """
    The plan as the other writer leaves it.
    """

    def pull_request(
        self, *, reference: PullRequestReference
    ) -> PullRequestRecord | None:
        if not self.looked_up:
            self.repository.update_notes_branch_file(
                relative_path=PlanDocument.MANIFEST.path_within_notes_branch(
                    plan_identifier=self.manifest.identifier
                ),
                content=self.manifest.text,
            )
        return super().pull_request(reference=reference)


def test_a_move_keeps_what_another_writer_saved_meanwhile(
    exporting_repository: ScratchRepository,
    dataset_handover: PlanHandover,
    tmp_path: Path,
):
    """
    The move is made again on the plans as they are when its push is accepted.
    """
    upstream = plan_named(dataset_handover, HandedOverPlan.UPSTREAM).manifest
    edited = PlanItem(
        content={
            **upstream.item_named(identifier=MOVED_ITEM).content,
            ManifestKey.STATUS.key: ItemStatus.BLOCKED.value,
        }
    )
    [_, left_behind] = upstream.items
    edited_upstream = PlanManifest(
        content={
            **upstream.content,
            ManifestKey.ITEMS.key: [edited.content, left_behind.content],
        }
    )

    ItemMove(
        plan_identifier=HandedOverPlan.UPSTREAM,
        item_identifier=MOVED_ITEM,
        destination_plan_identifier=HandedOverPlan.DOWNSTREAM,
        track=edited.content[ManifestKey.TRACK.key],
        origin_url=plans_repository().clone_url,
        notes_repository=None,
        pull_request_source=EditWhilePullRequestsAreRead(
            repository=exporting_repository, manifest=edited_upstream
        ),
    ).push(project_root=exporting_repository.project_root)

    published = published_items_by_plan(
        exporting_repository, checkout_directory=tmp_path / "published"
    )
    assert published[HandedOverPlan.DOWNSTREAM][MOVED_ITEM].content == edited.content
    assert set(published[HandedOverPlan.UPSTREAM]) == {DEPENDENT_LEFT_BEHIND}
