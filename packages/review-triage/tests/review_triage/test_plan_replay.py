"""
Tests for :mod:`basstler.review_triage.recorded_plans` and
:mod:`basstler.review_triage.plan_replay`: a file proven mechanical by replaying, on the
base, the code modification plan a commit records.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path, PurePosixPath

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.git.commands import CommitTrailer
from basstler.git.commit_range import CommitRange
from basstler.git.revision import UnresolvedRevision
from basstler.git_option import GitOption
from basstler.git_subcommand import GitSubcommand
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.locations import PathEnumeration
from basstler.review_triage.comparison import MechanicalChange, MechanicalFile
from basstler.review_triage.exceptions import UnknownRecordedPlanError
from basstler.review_triage.recorded_plans import (
    PlanRecord,
    RecordedPlan,
)
from basstler.review_triage.triage import PullRequestTriager

from basstler_testing.scratch_repository import ScratchRepository
from .conftest import commit_trees, committed_pull_request, pull_request_between
from .samples import WorkspacePackagesSample

# %% the sample's commit and files


class SplitCommitMessage(StrEnum):
    """
    The messages the sample's split is committed with.
    """

    RECORDING_PLAN = (
        f"Split the package\n\n{CommitTrailer.CODE_MODIFICATION_PLAN}: "
        f"{RecordedPlan.WORKSPACE_PACKAGES.recorded_name}\n"
    )
    """
    Records that the commit applied the workspace packages plan.
    """


class SplitFile(PathEnumeration):
    """
    The files of the sample the tests single out.
    """

    EDITED_MODULE = Path("packages/core/src/basstler/bash.py")
    """
    A file of the head that :func:`edited_beyond_the_plan` changes further.
    """

    IMPORT_REWRITTEN = Path("packages/core/tests/test_bash.py")
    """
    A test whose relative import of a shared helper the plan rewrites as an absolute
    one, following the helper's module to where the sample moves it.
    """

    NOT_UTF_8_BASE = Path("tests/dataset/accents.txt")
    """
    A dataset file added to the base, in an encoding other than UTF-8.
    """

    NOT_UTF_8_HEAD = Path("test_support/basstler_testing/dataset/accents.txt")
    """
    Where the plan moves :attr:`NOT_UTF_8_BASE`.
    """


# %% recording a plan


def test_a_commit_records_the_plan_its_trailer_names(
    scratch_repository: ScratchRepository,
):
    """
    A trailer naming a plan records that its commit applied the plan.
    """
    commits = commit_trees(
        scratch_repository,
        {Path("a.txt"): "a\n"},
        {Path("a.txt"): "b\n"},
        SplitCommitMessage.RECORDING_PLAN,
    )

    assert PlanRecord.recorded_in(commits=commits) == (
        PlanRecord(
            revision=commits.end_commits.head,
            plan=RecordedPlan.WORKSPACE_PACKAGES,
        ),
    )


def test_a_trailer_names_the_release_that_applied_the_plan(
    scratch_repository: ScratchRepository,
):
    """
    The release behind the plan's name becomes the record's release.
    """
    release = "3.25.2"
    commits = commit_trees(
        scratch_repository,
        {Path("a.txt"): "a\n"},
        {Path("a.txt"): "b\n"},
        f"Split the package\n\n{CommitTrailer.CODE_MODIFICATION_PLAN}: {RecordedPlan.WORKSPACE_PACKAGES.recorded_name} "
        f"{PlanRecord.release_prefix}{release}\n",
    )

    assert PlanRecord.recorded_in(commits=commits) == (
        PlanRecord(
            revision=commits.end_commits.head,
            plan=RecordedPlan.WORKSPACE_PACKAGES,
            release=release,
        ),
    )


def test_a_commit_without_the_trailer_records_no_plan(
    scratch_repository: ScratchRepository,
):
    """
    A message without the trailer makes no record.
    """
    commits = commit_trees(
        scratch_repository, {Path("a.txt"): "a\n"}, {Path("a.txt"): "b\n"}
    )

    assert PlanRecord.recorded_in(commits=commits) == ()


def test_an_argument_names_a_commit_and_the_plan_it_applied():
    """
    An argument makes the record of the commit and plan it names.
    """
    assert PlanRecord.from_argument(
        argument=f"d9dd4b5b{PlanRecord.separator}{RecordedPlan.WORKSPACE_PACKAGES.recorded_name}"
    ) == PlanRecord(
        revision=UnresolvedRevision(expression="d9dd4b5b"),
        plan=RecordedPlan.WORKSPACE_PACKAGES,
    )


def test_an_argument_naming_no_known_plan_is_refused():
    """
    A plan the triage cannot replay is refused by name.
    """
    with pytest.raises(UnknownRecordedPlanError):
        PlanRecord.from_argument(argument=f"d9dd4b5b{PlanRecord.separator}no-such-plan")


# %% replaying the plan in a triage


@pytest.fixture
def recorded_split(scratch_repository: ScratchRepository) -> PullRequestChanges:
    """
    :return: The sample split committed with a message recording the plan.
    """
    return committed_pull_request(
        scratch_repository,
        WorkspacePackagesSample.BASE_TREE,
        WorkspacePackagesSample.HEAD_TREE,
        SplitCommitMessage.RECORDING_PLAN,
    )


@pytest.fixture
def unrecorded_split(scratch_repository: ScratchRepository) -> PullRequestChanges:
    """
    :return: The sample split committed with a message recording nothing.
    """
    return committed_pull_request(
        scratch_repository,
        WorkspacePackagesSample.BASE_TREE,
        WorkspacePackagesSample.HEAD_TREE,
    )


def replayed_paths(
    changes: PullRequestChanges, triager: PullRequestTriager
) -> set[PurePosixPath]:
    """
    :param changes: A pull request and the files it changes.
    :param triager: How it is triaged.
    :return: The files the triage proves mechanical by replaying the workspace
        packages plan.
    """
    return {
        verdict.change.path
        for verdict in triager.triage(changes=changes).mechanical_files
        if MechanicalChange.PLAN_REPLAYED in verdict.kinds
    }


def test_every_file_a_recorded_plan_changed_is_mechanical(
    recorded_split: PullRequestChanges,
):
    """
    The replay reproduces every file of a split nothing else edited.
    """
    assert replayed_paths(recorded_split, PullRequestTriager()) == {
        change.path for change in recorded_split.files
    }


def test_a_plan_named_on_the_command_line_is_replayed_too(
    unrecorded_split: PullRequestChanges,
):
    """
    A plan given to the triager proves the files as a recorded one does.
    """
    triager = PullRequestTriager(
        plan_records=(
            PlanRecord(
                revision=unrecorded_split.commits.end_commits.head,
                plan=RecordedPlan.WORKSPACE_PACKAGES,
            ),
        )
    )

    assert replayed_paths(unrecorded_split, triager) == {
        change.path for change in unrecorded_split.files
    }


def test_without_a_record_a_rewritten_import_following_a_module_move_is_mechanical(
    unrecorded_split: PullRequestChanges,
):
    """
    The relative import the plan rewrites resolves to the helper's old module, whose
    detected move the absolute import follows, so no file needs review.
    """
    triage = PullRequestTriager().triage(changes=unrecorded_split)

    assert triage.files_needing_review == ()


def test_a_plan_recorded_before_the_triaged_commits_is_not_replayed(
    unrecorded_split: PullRequestChanges,
):
    """
    The base commit's plan is already part of the tree the triage starts from.
    """
    triager = PullRequestTriager(
        plan_records=(
            PlanRecord(
                revision=unrecorded_split.commits.end_commits.base,
                plan=RecordedPlan.WORKSPACE_PACKAGES,
            ),
        )
    )

    assert replayed_paths(unrecorded_split, triager) == set()


@pytest.fixture
def edited_beyond_the_plan(scratch_repository: ScratchRepository) -> PullRequestChanges:
    """
    :return: The sample split recording the plan, one of its modules edited further.
    """
    head = WorkspacePackagesSample.HEAD_TREE.files()
    head[SplitFile.EDITED_MODULE] += "\nSHELL_NAME = 'bash'\n"
    return pull_request_between(
        commit_trees(
            scratch_repository,
            WorkspacePackagesSample.BASE_TREE.files(),
            head,
            SplitCommitMessage.RECORDING_PLAN,
        )
    )


def test_a_file_changed_beyond_the_plan_needs_review(
    edited_beyond_the_plan: PullRequestChanges,
):
    """
    The one module edited by hand is the one file left for review.
    """
    triage = PullRequestTriager().triage(changes=edited_beyond_the_plan)

    assert {verdict.change.path for verdict in triage.files_needing_review} == {
        PurePosixPath(SplitFile.EDITED_MODULE)
    }


def test_a_moved_file_whose_imports_the_plan_rewrote_is_a_replayed_move(
    recorded_split: PullRequestChanges,
):
    """
    Its change is named as the plan's replay and as a move.
    """
    verdict = next(
        verdict
        for verdict in PullRequestTriager().triage(changes=recorded_split).files
        if verdict.change.path == PurePosixPath(SplitFile.IMPORT_REWRITTEN)
    )

    assert verdict == MechanicalFile(
        change=verdict.change,
        kinds=frozenset(
            {
                MechanicalChange.PLAN_REPLAYED,
                MechanicalChange.MOVE,
            }
        ),
    )


@pytest.fixture
def moved_file_not_utf_8(scratch_repository: ScratchRepository) -> PullRequestChanges:
    """
    :return: The sample split recording the plan, with a file that is not UTF-8 both
        moved as the plan moves it and edited.
    """
    git = scratch_repository.git
    for path, text in WorkspacePackagesSample.BASE_TREE.files().items():
        scratch_repository.write(relative_path=path, content=text)
    moved_from = scratch_repository.project_root / SplitFile.NOT_UTF_8_BASE
    moved_from.write_bytes(b"caf\xe9\n" * 9)
    scratch_repository.commit_everything(message="base")
    base_commit = git.commit_at(revision=UnresolvedRevision.head)
    scratch_repository.run_git(
        GitSubcommand.REMOVE, GitOption.RECURSIVE, GitOption.QUIET, "."
    )
    for path, text in WorkspacePackagesSample.HEAD_TREE.files().items():
        scratch_repository.write(relative_path=path, content=text)
    moved_to = scratch_repository.project_root / SplitFile.NOT_UTF_8_HEAD
    moved_to.write_bytes(b"caf\xe9\n" * 9 + b"th\xe9\n")
    scratch_repository.commit_everything(message=SplitCommitMessage.RECORDING_PLAN)
    head_commit = git.commit_at(revision=UnresolvedRevision.head)
    return pull_request_between(
        CommitRange(
            git=git,
            end_commits=BaseAndHead(base=base_commit, head=head_commit),
        )
    )


def test_a_file_that_is_not_utf_8_changed_beyond_the_plan_needs_review(
    moved_file_not_utf_8: PullRequestChanges,
):
    """
    Its missing text is not taken for a deletion the plan reproduces.
    """
    triage = PullRequestTriager().triage(changes=moved_file_not_utf_8)

    assert {verdict.change.path for verdict in triage.files_needing_review} == {
        PurePosixPath(SplitFile.NOT_UTF_8_HEAD)
    }


def test_files_judged_by_several_processes_are_replayed_too(
    recorded_split: PullRequestChanges,
):
    """
    The replay and its plans reach the processes judging files.
    """
    triager = PullRequestTriager(workers=2, files_per_worker=1)

    assert replayed_paths(recorded_split, triager) == {
        change.path for change in recorded_split.files
    }
