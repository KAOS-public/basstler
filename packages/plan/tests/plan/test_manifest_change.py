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

    RECORDED_ITEMS_DROPPED = "recorded-items-dropped.yaml"
    """
    :attr:`RECORDED_DONE` once saved, without the items that are done.
    """

    RECORDED_ITEMS_DROPPED_AND_DEPENDENCIES_RELEASED = (
        "recorded-items-dropped-and-dependencies-released.yaml"
    )
    """
    :attr:`RECORDED_ITEMS_DROPPED` once two items of the other plan landed as well.
    """

    REPEATED_BY_NAME = "repeated-by-name.yaml"
    """
    A plan whose second item repeats the first one's list by the name it was given.
    """

    ITEMS_LANDED = "items-landed.yaml"
    """
    A plan of which four items have landed.
    """

    LANDED_ITEMS_REMOVED = "landed-items-removed.yaml"
    """
    :attr:`ITEMS_LANDED` once saved, counting the items it lost.
    """

    ITEMS_IN_BRACKETS = "items-in-brackets.yaml"
    """
    A plan that writes its list of items in brackets, the first of them landed.
    """

    INDENTED_DOCUMENT = "indented-document.yaml"
    """
    A plan whose every line is indented, the first of its items landed.
    """

    EMPTY_STATUS = "empty-status.yaml"
    """
    A plan whose only item has no status yet and waits for the other plan.
    """

    EMPTY_STATUS_RELEASED = "empty-status-released.yaml"
    """
    :attr:`EMPTY_STATUS` once the item it waits for landed.
    """

    OTHER_PLAN = "other-plan.yaml"
    """
    The plan the others wait for, whose items ``first`` and ``second`` have landed and
    whose item ``fourth`` has the merged pull request the others' first item has.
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


class PlanWrittenWhole(StrEnum):
    """
    The plans of :attr:`DatasetLocation.PLANS_WRITTEN_WHOLE`, whose item ``first`` is in
    progress and whose item ``second`` waits for ``other-plan/first``, each written in a
    way that leaves no single place to change.
    """

    STATUS_OVER_SEVERAL_LINES = "status-over-several-lines.yaml"
    """
    A status that stands on the lines below its key.
    """

    REPEATED_KEY = "repeated-key.yaml"
    """
    An item that sets its dependencies twice, of which YAML keeps the last.
    """

    ITEMS_LISTED_TWICE = "items-listed-twice.yaml"
    """
    A plan that lists its items twice, of which YAML keeps the last.
    """

    KEYS_BEHIND_QUESTION_MARKS = "keys-behind-question-marks.yaml"
    """
    A key on a line of its own, with its colon on the next.
    """

    ANOTHER_LINE_BREAK = "another-line-break.yaml"
    """
    A comment that ends with a character YAML breaks lines at and an editor may not.
    """

    NAMED_LIST = "named-list.yaml"
    """
    A list given a name other values could repeat it by.
    """

    TYPED_LIST = "typed-list.yaml"
    """
    A list with its type written out.
    """

    COPIED_ITEM = "copied-item.yaml"
    """
    An item copied with its id, of which only the copy has dependencies.
    """

    @property
    def text(self) -> str:
        """
        The plan as written.
        """
        return TextFile(path=DatasetLocation.PLANS_WRITTEN_WHOLE / self).read()


class ItemsKeyWriting(StrEnum):
    """
    The plans of :attr:`DatasetLocation.LANDED_ITEMS_COUNTED_ABOVE_THE_ITEMS`, by how
    the key of the items is written.
    """

    ITEMS_FIRST = "items-first"
    """
    On the plan's first line.
    """

    ITEMS_FIRST_UNDER_A_COMMENT = "items-first-under-a-comment"
    """
    As the first key, with only a comment above it.
    """

    KEY_IN_QUOTES = "key-in-quotes"
    """
    In quotes.
    """

    KEY_APART_FROM_ITS_COLON = "key-apart-from-its-colon"
    """
    With a space before its colon.
    """

    @property
    def text_before(self) -> str:
        """
        The plan before a save.
        """
        return TextFile(path=self.directory / "before.yaml").read()

    @property
    def text_after(self) -> str:
        """
        The plan after a save.
        """
        return TextFile(path=self.directory / "after.yaml").read()

    @property
    def directory(self) -> Path:
        """
        Where both are.
        """
        return DatasetLocation.LANDED_ITEMS_COUNTED_ABOVE_THE_ITEMS / self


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


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (CommentedPlan.BEFORE, CommentedPlan.DEPENDENCIES_RELEASED),
        (CommentedPlan.EMPTY_STATUS, CommentedPlan.EMPTY_STATUS_RELEASED),
    ],
)
def test_releasing_dependencies_keeps_every_other_character(
    before: CommentedPlan, after: CommentedPlan, plans_directory: Path
):
    """
    Another plan loses the entries naming what landed, each with the comments directly
    above it, and nothing else.
    """
    manifest = saved(plan=before, plans_directory=plans_directory)

    stage(manifest=CommentedPlan.OTHER_PLAN.path, plans_directory=plans_directory)

    assert TextFile(path=manifest).read() == after.text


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
        before.text.partition(count.format(4))[0]
        == (TextFile(path=manifest).read().partition(count.format(5))[0])
    )


@pytest.mark.parametrize("writing", ItemsKeyWriting)
def test_removing_the_first_landed_item_counts_it_above_the_items(
    writing: ItemsKeyWriting, tmp_path: Path
):
    """
    A plan without a count gets it above the items and the comments directly above them,
    however their key is written.
    """
    manifest = tmp_path / PlanDocument.MANIFEST

    ManifestChange(
        written_text=writing.text_before,
        changed_manifest=PlanManifest.from_yaml(
            text=writing.text_before
        ).without_landed_items(),
    ).write(path=manifest)

    assert TextFile(path=manifest).read() == writing.text_after


# %% dropping the merged items of every plan at session start


def drop_merged_items(
    *, plans: list[CommentedPlan], notes: Path, source: RecordedPullRequestSource
) -> dict[CommentedPlan, Path]:
    """
    Start a session with *plans* saved.

    :param plans: The saved plans.
    :param notes: The notes branch's checkout.
    :param source: The pull requests of their items.
    :return: The manifest of each plan.
    """
    manifests = {}
    for plan in plans:
        directory = (
            notes
            / ProjectLocation.PLANS
            / PlanManifest.from_yaml(text=plan.text).identifier
        )
        directory.mkdir(parents=True)
        shutil.copyfile(
            DatasetLocation.ROADMAP_OF_STANDING_RULES, directory / PlanDocument.ROADMAP
        )
        manifests[plan] = directory / PlanDocument.MANIFEST
        shutil.copyfile(plan.path, manifests[plan])
    MergedItemsInEveryPlan(pull_request_source=source).apply(root=notes)
    return manifests


def test_dropping_the_merged_items_of_every_plan_keeps_every_other_character(
    tmp_path: Path, merged_pull_requests: RecordedPullRequestSource
):
    """
    A session start that finds items merged takes them out and changes nothing else.
    """
    manifests = drop_merged_items(
        plans=[CommentedPlan.BEFORE], notes=tmp_path, source=merged_pull_requests
    )

    assert (
        TextFile(path=manifests[CommentedPlan.BEFORE]).read()
        == CommentedPlan.RECORDED_ITEMS_DROPPED.text
    )


def test_a_plan_whose_dependencies_land_at_the_same_session_start_keeps_its_comments(
    tmp_path: Path, merged_pull_requests: RecordedPullRequestSource
):
    """
    Items merged in two plans at once, one waiting for the other, leave the waiting plan
    without its merged items and without the dependencies that landed.
    """
    manifests = drop_merged_items(
        plans=[CommentedPlan.OTHER_PLAN, CommentedPlan.BEFORE],
        notes=tmp_path,
        source=merged_pull_requests,
    )

    assert (
        TextFile(path=manifests[CommentedPlan.BEFORE]).read()
        == CommentedPlan.RECORDED_ITEMS_DROPPED_AND_DEPENDENCIES_RELEASED.text
    )


# %% a plan that cannot be edited in place


def test_a_plan_repeating_a_value_by_name_is_written_whole_with_a_warning(
    plans_directory: Path, capsys: pytest.CaptureFixture[str]
):
    """
    Editing a list two items share would change both or neither, so the plan is written
    anew, and the reader is told which plan lost its comments.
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
    assert released.identifier in capsys.readouterr().err


@pytest.mark.parametrize(
    "plan", [CommentedPlan.ITEMS_IN_BRACKETS, CommentedPlan.INDENTED_DOCUMENT]
)
def test_a_plan_without_lines_to_remove_or_count_on_is_written_whole_with_a_warning(
    plan: CommentedPlan, plans_directory: Path, capsys: pytest.CaptureFixture[str]
):
    """
    A landed item in a list in brackets has no lines of its own to remove, and a plan
    whose keys open no line has none above its items to count them on.
    """
    before = PlanManifest.from_yaml(text=plan.text)

    manifest = stage(manifest=plan.path, plans_directory=plans_directory)

    assert TextFile(path=manifest).read() == before.without_landed_items().text
    assert before.identifier in capsys.readouterr().err


@pytest.mark.parametrize("plan", PlanWrittenWhole)
def test_a_plan_without_a_single_place_to_change_is_written_whole_with_a_warning(
    plan: PlanWrittenWhole, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    """
    Each way of writing a value that an edit in place would break has the plan written
    anew, and the reader is told which plan lost its comments.
    """
    changed = (
        PlanManifest.from_yaml(text=plan.text)
        .mark_items_done(identifiers={"first"})
        .without_dependencies(identifiers={"other-plan/first"})
    )
    manifest = tmp_path / PlanDocument.MANIFEST

    ManifestChange(written_text=plan.text, changed_manifest=changed).write(
        path=manifest
    )

    assert TextFile(path=manifest).read() == changed.text
    assert changed.identifier in capsys.readouterr().err
