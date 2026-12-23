"""
Tests for :mod:`basstler.plan.manifest_change`: a save that changes a few values of a
plan keeps every other line as it was written.
"""

from __future__ import annotations

import shutil
from enum import StrEnum
from pathlib import Path

import pytest

from basstler.exit_codes import ManifestToolsExitCode
from basstler.github.repository import PullRequestReference
from basstler.locations import ProjectLocation
from basstler.plan.dependencies import ItemReference
from basstler.plan.manifest_change import ManifestChange
from basstler.plan.merged_items.every_plan import MergedItemsInEveryPlan
from basstler.plan.merged_items.plan_items import MergedItems
from basstler.plan.model import ItemStatus, ManifestKey, PlanDocument, PlanManifest
from basstler.plan.size_limits import PlanFiles
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.recorded_pull_requests import MERGED, RecordedPullRequestSource

# %% the plans the tests change


class CommentedPlan(StrEnum):
    """
    The plans of :attr:`DatasetLocation.MANIFEST_CHANGES`.
    """

    BEFORE = "before.yaml"
    """
    The plan as written by hand.
    """

    RECORDED_DONE = "recorded-done.yaml"
    """
    The plan once the pull requests of three of its items merged.
    """

    DEPENDENCIES_RELEASED = "dependencies-released.yaml"
    """
    The plan once two items of another plan landed.
    """

    REPEATED_BY_NAME = "repeated-by-name.yaml"
    """
    A plan whose second item repeats the first one's list by the name it was given.
    """

    ITEMS_LANDED = "items-landed.yaml"
    """
    A plan whose first, third and last items have landed.
    """

    LANDED_ITEMS_REMOVED = "landed-items-removed.yaml"
    """
    :attr:`ITEMS_LANDED` once saved, counting the three items it lost.
    """

    ITEMS_IN_BRACKETS = "items-in-brackets.yaml"
    """
    A plan that writes its list of items in brackets, the first of them landed.
    """

    OTHER_PLAN = "other-plan.yaml"
    """
    The plan the others wait for, whose items ``first`` and ``second`` have landed.
    """

    @property
    def path(self) -> Path:
        """
        The plan's file.
        """
        return DatasetLocation.MANIFEST_CHANGES / self

    @property
    def text(self) -> str:
        """
        The plan as written.
        """
        return TextFile(path=self.path).read()


@pytest.fixture
def plans_directory(tmp_path: Path) -> Path:
    """
    :return: The directory every saved plan has a directory in.
    """
    return tmp_path


def saved(*, plan: CommentedPlan, plans_directory: Path) -> Path:
    """
    Save *plan* among the plans.

    :param plan: The plan to save.
    :param plans_directory: Where every plan is saved.
    :return: Its manifest.
    """
    manifest = plans_directory / "waiting-plan" / PlanDocument.MANIFEST
    manifest.parent.mkdir()
    shutil.copyfile(plan.path, manifest)
    return manifest


def stage(*, manifest: Path, plans_directory: Path) -> Path:
    """
    Save an edited plan as ``save-plan.sh`` does.

    :param manifest: The edited manifest.
    :param plans_directory: Where every plan is saved.
    :return: The saved manifest.
    """
    destination = plans_directory / PlanManifest.from_file(path=manifest).identifier
    files = PlanFiles(
        manifest=destination / PlanDocument.MANIFEST,
        roadmap=destination / PlanDocument.ROADMAP,
    )
    PlanFiles(
        manifest=manifest, roadmap=DatasetLocation.ROADMAP_OF_STANDING_RULES
    ).stage(destination=files)
    return files.manifest


# %% recording items done


@pytest.fixture
def merged_pull_requests() -> RecordedPullRequestSource:
    """
    :return: A GitHub on which the pull requests of the items that
        :attr:`CommentedPlan.RECORDED_DONE` has done are merged.
    """
    plan = PlanManifest.from_yaml(text=CommentedPlan.RECORDED_DONE.text)
    return RecordedPullRequestSource(
        records={
            PullRequestReference(
                repository=plan.default_repository, number=item.pull_request_number
            ): MERGED
            for item in plan.items
            if item.status is ItemStatus.DONE
        }
    )


def test_recording_items_done_keeps_every_other_character(
    plans_directory: Path, merged_pull_requests: RecordedPullRequestSource
):
    """
    Recording items done changes their statuses and nothing else in the file.
    """
    manifest = saved(plan=CommentedPlan.BEFORE, plans_directory=plans_directory)

    assert (
        MergedItems.record(
            manifest_path=manifest, pull_request_source=merged_pull_requests
        )
        is ManifestToolsExitCode.SUCCESS
    )

    assert TextFile(path=manifest).read() == CommentedPlan.RECORDED_DONE.text


# %% releasing dependencies


def test_releasing_dependencies_keeps_every_other_character(plans_directory: Path):
    """
    Another plan loses the entries naming what landed, each with the comments directly
    above it, and nothing else.
    """
    manifest = saved(plan=CommentedPlan.BEFORE, plans_directory=plans_directory)

    stage(manifest=CommentedPlan.OTHER_PLAN.path, plans_directory=plans_directory)

    assert TextFile(path=manifest).read() == CommentedPlan.DEPENDENCIES_RELEASED.text


# %% removing landed items


def test_removing_landed_items_keeps_every_other_character(plans_directory: Path):
    """
    A save takes the landed items out, each with the comments directly above it and
    those indented under it, and counts them above the items.
    """
    manifest = stage(
        manifest=CommentedPlan.ITEMS_LANDED.path, plans_directory=plans_directory
    )

    assert TextFile(path=manifest).read() == CommentedPlan.LANDED_ITEMS_REMOVED.text


def test_removing_more_landed_items_adds_to_the_count_where_it_stands(
    plans_directory: Path,
):
    """
    A plan that lost items before has its count changed in place.
    """
    before = CommentedPlan.LANDED_ITEMS_REMOVED
    edited = saved(plan=before, plans_directory=plans_directory)
    plan = PlanManifest.from_yaml(text=before.text)
    ManifestChange(
        written_text=before.text,
        changed_manifest=plan.mark_items_done(identifiers={plan.items[0].identifier}),
    ).write(path=edited)

    manifest = stage(manifest=edited, plans_directory=plans_directory)

    count = f"{ManifestKey.LANDED_ITEM_COUNT.key}: {{}}\n"
    assert (
        before.text.partition(count.format(3))[0]
        == (TextFile(path=manifest).read().partition(count.format(4))[0])
    )


def test_dropping_the_merged_items_of_every_plan_writes_what_a_save_writes(
    tmp_path: Path, merged_pull_requests: RecordedPullRequestSource
):
    """
    A session start that finds items merged leaves the plan as saving it with those
    items recorded done does.
    """
    every_plan = tmp_path / "notes" / ProjectLocation.PLANS
    every_plan.mkdir(parents=True)
    manifest = saved(plan=CommentedPlan.BEFORE, plans_directory=every_plan)
    shutil.copyfile(
        DatasetLocation.ROADMAP_OF_STANDING_RULES,
        manifest.with_name(PlanDocument.ROADMAP),
    )

    MergedItemsInEveryPlan(pull_request_source=merged_pull_requests).apply(
        root=tmp_path / "notes"
    )

    by_a_save = stage(
        manifest=CommentedPlan.RECORDED_DONE.path, plans_directory=tmp_path / "saved"
    )
    assert TextFile(path=manifest).read() == TextFile(path=by_a_save).read()


# %% a plan that cannot be edited in place


def test_a_plan_repeating_a_value_by_name_is_written_whole_with_a_warning(
    plans_directory: Path, capsys: pytest.CaptureFixture[str]
):
    """
    Editing a list two items share would change both or neither, so the plan is written
    anew, and the reader is told which file lost its comments.
    """
    plan = CommentedPlan.REPEATED_BY_NAME
    manifest = saved(plan=plan, plans_directory=plans_directory)

    stage(manifest=CommentedPlan.OTHER_PLAN.path, plans_directory=plans_directory)

    other_plan = PlanManifest.from_file(path=CommentedPlan.OTHER_PLAN.path)
    released = PlanManifest.from_yaml(text=plan.text).without_dependencies(
        identifiers={
            ItemReference(plan_id=other_plan.identifier, item_identifier=item).text
            for item in other_plan.landed_identifiers
        }
    )
    assert TextFile(path=manifest).read() == released.text
    assert manifest.as_posix() in capsys.readouterr().err


def test_a_plan_with_its_items_in_brackets_is_written_whole_with_a_warning(
    plans_directory: Path, capsys: pytest.CaptureFixture[str]
):
    """
    A landed item in a list in brackets has no lines of its own to remove.
    """
    plan = CommentedPlan.ITEMS_IN_BRACKETS

    manifest = stage(manifest=plan.path, plans_directory=plans_directory)

    assert (
        TextFile(path=manifest).read()
        == PlanManifest.from_yaml(text=plan.text).without_landed_items().text
    )
    assert manifest.as_posix() in capsys.readouterr().err
