"""
Tests for :mod:`basstler.plan.save_staging`: preparing a plan's save in a checkout of
the notes branch.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from basstler.github.client import HttpMethod
from basstler.github.exceptions import GitHubUnreachableError
from basstler.github.pull_request_source import PullRequestSource
from basstler.github.repository import Repository
from basstler.locations import ProjectLocation
from basstler.plan.deferred_dependencies import DeferredDependencyReport
from basstler.plan.exceptions import (
    PlanEditedSinceReadError,
    PlanValidationError,
    UnknownStatus,
)
from basstler.plan.manifest_tools import BranchIndex
from basstler.plan.model import (
    ItemStatus,
    ManifestKey,
    PlanDocument,
    PlanItem,
    PlanManifest,
)
from basstler.plan.save_staging import PlanSave
from basstler.plan.size_limits import StagedPlan
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.plan.deferred_plans import (
    DeferredDependencyPlan,
    deferred_dependency_plan_directory,
)
from basstler_testing.plan_dataset import LandedItemsPlan
from basstler_testing.recorded_pull_requests import (
    MERGED,
    RecordedPullRequestSource,
    UnreachablePullRequestSource,
)

# %% a save of the dataset plan


@pytest.fixture
def plan() -> LandedItemsPlan:
    """
    :return: The plan with one landed item, one in progress and one not started.
    """
    return LandedItemsPlan.read()


def save_of(
    plan_manifest: PlanManifest,
    directory: Path,
    pull_request_source: PullRequestSource,
    origin_url: str | None = None,
) -> PlanSave:
    """
    :param plan_manifest: The plan as the session wrote it, saved for the first time.
    :param directory: An empty directory to hold the save's plan versions and checkout.
    :param pull_request_source: Where the save reads which items' pull requests merged.
    :param origin_url: The saving checkout's origin, the plan's own repository if
        ``None``.
    :return: The save of that plan into an empty checkout of the notes branch.
    """
    session = directory / "session"
    session.mkdir()
    plan_manifest.write(path=session / PlanDocument.MANIFEST)
    shutil.copyfile(
        DatasetLocation.ROADMAP_OF_STANDING_RULES, session / PlanDocument.ROADMAP
    )
    read = directory / "read"
    read.mkdir()
    notes_checkout = directory / "notes"
    notes_checkout.mkdir()
    return PlanSave(
        plan_identifier=plan_manifest.identifier,
        read=read,
        session=session,
        notes_checkout=notes_checkout,
        origin_url=origin_url or plan_manifest.default_repository.clone_url,
        pull_request_source=pull_request_source,
    )


def saved_manifest(save: PlanSave) -> Path:
    """
    :return: Where *save* writes its plan's manifest in the notes checkout.
    """
    return save.notes_checkout / PlanDocument.MANIFEST.path_within_notes_branch(
        plan_identifier=save.plan_identifier
    )


# %% staging the plan


def test_a_save_writes_the_plan_without_its_landed_items(
    plan: LandedItemsPlan, tmp_path: Path
):
    """
    A save writes the merged plan into the notes checkout, its landed items pruned.
    """
    save = save_of(plan.manifest, tmp_path, RecordedPullRequestSource())

    staged = save.stage()

    assert staged == StagedPlan.SAVED
    assert PlanManifest.from_file(path=saved_manifest(save)) == (
        plan.manifest.without_landed_items()
    )


def test_a_save_rewrites_the_branch_index(plan: LandedItemsPlan, tmp_path: Path):
    """
    A save rewrites the branch index from the plans the checkout holds after it.
    """
    save = save_of(plan.manifest, tmp_path, RecordedPullRequestSource())

    save.stage()

    index = BranchIndex(
        scratch_directory=save.notes_checkout,
        plans_directory=ProjectLocation.PLANS,
        manifest_filename=PlanDocument.MANIFEST,
    )
    assert TextFile(
        path=save.notes_checkout / ProjectLocation.PLAN_BRANCH_INDEX
    ).read() == (index.render())


def test_a_save_drops_an_item_whose_pull_request_merged(
    plan: LandedItemsPlan, tmp_path: Path
):
    """
    An item whose pull request merged is recorded done, so the save prunes it.
    """
    merged_reference = plan.pull_request_of_item_with_status(
        status=ItemStatus.IN_PROGRESS
    )
    save = save_of(
        plan.manifest,
        tmp_path,
        RecordedPullRequestSource(records={merged_reference: MERGED}),
    )

    save.stage()

    merged_item = plan.item_with_status(status=ItemStatus.IN_PROGRESS)
    assert PlanManifest.from_file(path=saved_manifest(save)) == (
        plan.manifest.mark_items_done(
            identifiers={merged_item.identifier}
        ).without_landed_items()
    )


def test_a_save_goes_ahead_when_github_cannot_be_read(
    plan: LandedItemsPlan, tmp_path: Path
):
    """
    A save GitHub does not answer is still written, without recording merged items.
    """
    failure = GitHubUnreachableError(
        method=HttpMethod.GET, path="repos/owner/repo/pulls", reason="down"
    )
    save = save_of(
        plan.manifest, tmp_path, UnreachablePullRequestSource(failure=failure)
    )

    staged = save.stage()

    assert staged == StagedPlan.SAVED
    assert PlanManifest.from_file(path=saved_manifest(save)) == (
        plan.manifest.without_landed_items()
    )


def test_a_save_of_a_plan_whose_items_all_merged_removes_it(
    plan: LandedItemsPlan, tmp_path: Path
):
    """
    A plan whose every item merged is removed from the checkout instead of written.
    """
    plan_of_pull_requests = PlanManifest(
        content={
            **plan.manifest.content,
            ManifestKey.ITEMS.key: [
                item.content
                for item in plan.manifest.items
                if item.pull_request_number is not None
            ],
        }
    )
    merged_reference = plan.pull_request_of_item_with_status(
        status=ItemStatus.IN_PROGRESS
    )
    save = save_of(
        plan_of_pull_requests,
        tmp_path,
        RecordedPullRequestSource(records={merged_reference: MERGED}),
    )

    staged = save.stage()

    assert staged == StagedPlan.REMOVED
    assert not saved_manifest(save).exists()


def test_two_sessions_saving_in_turn_count_a_landed_item_once(
    plan: LandedItemsPlan, tmp_path: Path
):
    """
    Each session holds a copy of the plan from before the item was dropped.
    """
    first_directory = tmp_path / "first"
    first_directory.mkdir()
    first = save_of(plan.manifest, first_directory, RecordedPullRequestSource())
    first.stage()
    second_directory = tmp_path / "second"
    second_directory.mkdir()
    second = replace(
        save_of(plan.manifest, second_directory, RecordedPullRequestSource()),
        read=first.destination.manifest.parent,
        notes_checkout=first.notes_checkout,
    )
    retitle(second.session)

    second.stage()

    session = PlanManifest.from_file(path=second.session / PlanDocument.MANIFEST)
    assert PlanManifest.from_file(path=saved_manifest(second)) == (
        session.without_landed_items()
    )


def retitle(plan_directory: Path) -> None:
    """
    Give the plan in *plan_directory* another title.
    """
    manifest = PlanManifest.from_file(path=plan_directory / PlanDocument.MANIFEST)
    PlanManifest(
        content={**manifest.content, ManifestKey.TITLE.key: "A plan with a new title"}
    ).write(path=plan_directory / PlanDocument.MANIFEST)


def add_standing_rule(plan_directory: Path) -> None:
    """
    Add a rule to the roadmap in *plan_directory*.
    """
    roadmap = TextFile(path=plan_directory / PlanDocument.ROADMAP)
    roadmap.write(text=f"{roadmap.read()}- One more rule.\n")


def finishing_save(plan: LandedItemsPlan, directory: Path) -> PlanSave:
    """
    :param plan: The plan as the session read it.
    :param directory: An empty directory to hold the save.
    :return: A save that finishes every item of *plan*, saved on the notes branch as the
        session read it.
    """
    save = save_of(
        plan.manifest.mark_items_done(
            identifiers={item.identifier for item in plan.manifest.items}
        ),
        directory,
        RecordedPullRequestSource(),
    )
    plan.manifest.write(path=save.read / PlanDocument.MANIFEST)
    shutil.copyfile(
        save.session / PlanDocument.ROADMAP, save.read / PlanDocument.ROADMAP
    )
    shutil.copytree(save.read, save.destination.manifest.parent)
    return save


def test_a_save_that_finishes_every_item_of_an_unchanged_plan_removes_it(
    plan: LandedItemsPlan, tmp_path: Path
):
    """
    A plan nobody else edited is removed.
    """
    save = finishing_save(plan, tmp_path)

    assert save.stage() is StagedPlan.REMOVED
    assert not save.destination.manifest.parent.exists()


@pytest.mark.parametrize("edit", [retitle, add_standing_rule])
def test_a_save_never_removes_a_plan_another_writer_edited_since_it_was_read(
    plan: LandedItemsPlan, tmp_path: Path, edit: Callable[[Path], None]
):
    """
    The plan is left as the other writer saved it.
    """
    save = finishing_save(plan, tmp_path)
    plan_directory = save.destination.manifest.parent
    edit(plan_directory)
    before = {path: path.read_bytes() for path in plan_directory.iterdir()}

    with pytest.raises(PlanEditedSinceReadError):
        save.stage()

    assert {path: path.read_bytes() for path in plan_directory.iterdir()} == before


@pytest.mark.parametrize("edit", [retitle, add_standing_rule])
def test_a_save_that_finishes_every_item_of_a_plan_the_session_edited_removes_it(
    plan: LandedItemsPlan, tmp_path: Path, edit: Callable[[Path], None]
):
    """
    An edit the session itself saved since it read the plan is no other writer's.
    """
    save = finishing_save(plan, tmp_path)
    edit(save.session)
    edit(save.destination.manifest.parent)

    assert save.stage() is StagedPlan.REMOVED


def test_a_save_from_a_checkout_of_another_repository_writes_nothing(
    plan: LandedItemsPlan, tmp_path: Path
):
    """
    A plan saved from a checkout of another repository is refused before anything is
    written.
    """
    another_repository = Repository.parse(text="someone-else/another-project")
    save = save_of(
        plan.manifest,
        tmp_path,
        RecordedPullRequestSource(),
        origin_url=another_repository.clone_url,
    )

    with pytest.raises(PlanValidationError):
        save.stage()

    assert not saved_manifest(save).exists()


def test_a_save_of_a_misspelt_status_is_refused_naming_it(
    plan: LandedItemsPlan, tmp_path: Path
):
    """
    The plan's rules are checked before an item's status is read to look up its pull
    request.
    """
    item = plan.item_with_status(status=ItemStatus.IN_PROGRESS)
    misspelt = "startd"
    content = plan.manifest.content
    items = [
        {**listed, ManifestKey.STATUS.key: misspelt}
        if PlanItem(content=listed) == item
        else listed
        for listed in content[ManifestKey.ITEMS.key]
    ]
    save = save_of(
        PlanManifest(content={**content, ManifestKey.ITEMS.key: items}),
        tmp_path,
        RecordedPullRequestSource(),
    )

    with pytest.raises(PlanValidationError) as refused:
        save.stage()

    assert refused.value.problems == [
        UnknownStatus(item_identifier=item.identifier, status=misspelt)
    ]
    assert not saved_manifest(save).exists()


# %% the items left depending on a deferred item


def test_a_save_reports_the_items_left_depending_on_a_deferred_item(tmp_path: Path):
    """
    The report reads the saved plan and the other plans as the checkout holds them.
    """
    deferring = DeferredDependencyPlan.DEFERRING
    waiting = DeferredDependencyPlan.WAITING
    save = save_of(
        PlanManifest.from_file(path=deferring.manifest),
        tmp_path,
        RecordedPullRequestSource(),
    )
    waiting_destination = save.plans_directory / waiting / PlanDocument.MANIFEST
    waiting_destination.parent.mkdir(parents=True)
    shutil.copyfile(waiting.manifest, waiting_destination)

    save.stage()

    assert save.deferred_dependency_report.deferred_dependencies == (
        DeferredDependencyReport(
            plan=deferring.plan, plan_directory=deferred_dependency_plan_directory()
        ).deferred_dependencies
    )
