"""
Splitting a pull request into a commit making only its mechanical changes and one making
every other change.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from basstler.git.commands import GitCommandFailed
from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git_option import GitOption
from basstler.git_reference import ReferenceNamespace
from basstler.git_subcommand import GitSubcommand, RemoteSubcommand
from basstler.github.constants import MaintenanceText
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.github.pull_request_description import PullRequestDescription
from basstler.github.repository import PullRequestReference
from basstler.git.commit_tree import CommitTree
from basstler.review_triage.exceptions import BaseBranchMergedError, UnprovenSplitError
from basstler.review_triage.mechanical_split import (
    MechanicalSplit,
    MechanicalSplitter,
    MechanicalSummary,
)
from basstler.review_triage.triage import PullRequestTriager, TriageOutcome
from basstler.text_file import UTF_8, TextFile

from basstler_testing.scratch_repository import ScratchRepository
from .conftest import (
    SAMPLE_REPOSITORY,
    commit_trees,
    committed_pull_request,
    pull_request_between,
)
from .samples import (
    DefinitionMoveAndRenameSample,
    DefinitionMoveEditedSample,
    FileSample,
    ModuleMoveSample,
    RenameMixedSample,
    RenameSampledSample,
    SampleTrees,
)

# %% fixtures


@pytest.fixture
def edited_move(scratch_repository: ScratchRepository) -> PullRequestChanges:
    """
    :return: The edited-move sample pull request, committed.
    """
    return committed_pull_request(
        scratch_repository,
        DefinitionMoveEditedSample.base_tree,
        DefinitionMoveEditedSample.head_tree,
    )


@pytest.fixture
def edited_move_split(
    scratch_repository: ScratchRepository, edited_move: PullRequestChanges
) -> MechanicalSplit:
    """
    :return: The edited-move sample pull request, split.
    """
    split = MechanicalSplitter(git=scratch_repository.git).split(changes=edited_move)
    assert split is not None
    return split


@pytest.fixture
def mixed_rename(scratch_repository: ScratchRepository) -> PullRequestChanges:
    """
    :return: The mixed-rename sample pull request, committed.
    """
    return committed_pull_request(
        scratch_repository, RenameMixedSample.base_tree, RenameMixedSample.head_tree
    )


def tree_files(
    scratch_repository: ScratchRepository, commit: GitCommit
) -> dict[Path, str]:
    """
    :param scratch_repository: The repository holding the commit.
    :param commit: A commit.
    :return: The content of each file of its tree, by its path in the tree.
    """
    committed = CommitTree(git=scratch_repository.git, commit=commit)
    return {
        Path(path): file.content.decode(UTF_8)
        for path, file in committed.committed_files.items()
    }


# %% the two commits


@pytest.mark.parametrize(
    ("base", "head", "mechanical"),
    [
        (
            DefinitionMoveEditedSample.base_tree,
            DefinitionMoveEditedSample.head_tree,
            DefinitionMoveEditedSample.MECHANICAL_TREE,
        ),
        (
            RenameMixedSample.base_tree,
            RenameMixedSample.head_tree,
            RenameMixedSample.MECHANICAL_TREE,
        ),
    ],
    ids=["moved definitions", "renames and a rewrapped line"],
)
def test_the_mechanical_commit_makes_every_change_proven_mechanical(
    scratch_repository: ScratchRepository,
    base: SampleTrees,
    head: SampleTrees,
    mechanical: SampleTrees,
):
    """
    Whole files and single statements whose change is mechanical take their head
    version; every other statement keeps its base version, renamed.
    """
    changes = committed_pull_request(scratch_repository, base, head)
    split = MechanicalSplitter(git=scratch_repository.git).split(changes=changes)
    assert split is not None
    assert tree_files(scratch_repository, split.mechanical_commit) == mechanical.files()


def test_a_module_edited_otherwise_keeps_no_gap_where_definitions_left_it(
    scratch_repository: ScratchRepository,
):
    """
    The lines of the definitions that left and the blank lines above them are gone from
    a module whose other change needs review.
    """
    sample = DefinitionMoveEditedSample
    board = Path("pkg/board.py")
    commits = commit_trees(
        scratch_repository,
        sample.base_tree.files(),
        {
            **sample.head_tree.files(),
            board: TextFile(path=sample.BOARD_SIZE_CHANGED.path).read(),
        },
    )
    split = MechanicalSplitter(git=scratch_repository.git).split(
        changes=pull_request_between(commits)
    )
    assert split is not None
    assert (
        tree_files(scratch_repository, split.mechanical_commit)[board]
        == sample.MECHANICAL_TREE.files()[board]
    )


def test_the_mechanical_commit_moves_a_definition_under_its_new_name(
    scratch_repository: ScratchRepository,
):
    """
    The class is in its new module under its new name, and only the edit of another file
    is left for the second commit.
    """
    sample = DefinitionMoveAndRenameSample
    commits = commit_trees(
        scratch_repository,
        sample.base_tree.files(),
        {
            **sample.head_tree.files(),
            Path("labels.py"): TextFile(path=sample.EDITED_LABELS.path).read(),
        },
    )
    split = MechanicalSplitter(git=scratch_repository.git).split(
        changes=pull_request_between(commits)
    )
    assert split is not None
    assert (
        tree_files(scratch_repository, split.mechanical_commit)
        == sample.head_tree.files()
    )


def test_the_remaining_commit_holds_the_head_tree(
    scratch_repository: ScratchRepository,
    edited_move: PullRequestChanges,
    edited_move_split: MechanicalSplit,
):
    """
    The split changes no file of the pull request.
    """
    git = scratch_repository.git
    assert git.tree_of(revision=edited_move_split.remaining_commit) == git.tree_of(
        revision=edited_move.commits.end_commits.head
    )


def test_the_mechanical_commit_follows_the_start_commit(
    scratch_repository: ScratchRepository,
    edited_move: PullRequestChanges,
    edited_move_split: MechanicalSplit,
):
    """
    The start commit, the mechanical commit and the remaining one are one line.
    """
    git = scratch_repository.git
    mechanical = edited_move_split.mechanical_commit
    assert git.parents_of(revision=mechanical) == (
        edited_move.commits.end_commits.base,
    )
    assert git.parents_of(revision=edited_move_split.remaining_commit) == (mechanical,)


def test_splitting_again_gives_the_same_commits(
    scratch_repository: ScratchRepository,
    edited_move: PullRequestChanges,
    edited_move_split: MechanicalSplit,
):
    """
    Both commits depend on nothing but the pull request.
    """
    assert (
        MechanicalSplitter(git=scratch_repository.git).split(changes=edited_move)
        == edited_move_split
    )


def test_a_wholly_mechanical_pull_request_is_not_split(
    scratch_repository: ScratchRepository,
):
    """
    A pull request only renaming leaves nothing for a second commit.
    """
    changes = committed_pull_request(
        scratch_repository,
        RenameSampledSample.base_tree,
        RenameSampledSample.head_tree,
    )
    assert MechanicalSplitter(git=scratch_repository.git).split(changes=changes) is None


def test_a_file_needing_review_is_left_out_of_the_mechanical_commit(
    scratch_repository: ScratchRepository,
):
    """
    The package initializer the pull request adds holds code, so it needs review; the
    module still moves into the package and the caller imports it from there.
    """
    changes = committed_pull_request(
        scratch_repository, ModuleMoveSample.base_tree, ModuleMoveSample.head_tree
    )
    split = MechanicalSplitter(git=scratch_repository.git).split(changes=changes)
    assert split is not None
    initializer = Path("package/storage/__init__.py")
    expected = {
        path: text
        for path, text in ModuleMoveSample.head_tree.files().items()
        if path != initializer
    }
    assert tree_files(scratch_repository, split.mechanical_commit) == expected


def test_a_module_that_does_not_parse_keeps_its_base_version(
    scratch_repository: ScratchRepository,
):
    """
    Nothing in a module holding merge conflict markers can be told mechanical.
    """
    sample = FileSample.CONFLICT_MARKERS.change()
    module = Path("point.py")
    changes = pull_request_between(
        commit_trees(
            scratch_repository,
            {module: sample.texts.base},
            {module: sample.texts.head},
        )
    )
    assert MechanicalSplitter(git=scratch_repository.git).split(changes=changes) is None


def test_a_change_started_before_a_base_branch_merge_is_refused(
    scratch_repository: ScratchRepository, mixed_rename: PullRequestChanges
):
    """
    A base branch that moved past the start commit and was merged into the head would be
    lost from the split commits.
    """
    git = scratch_repository.git
    scratch_repository.run_git(
        GitSubcommand.CHECKOUT,
        GitOption.QUIET,
        mixed_rename.commits.end_commits.base.object_hash,
    )
    scratch_repository.write(relative_path="unrelated.txt", content="base branch work")
    scratch_repository.commit_everything(message="base branch")
    base_branch = git.commit_at(revision=UnresolvedRevision.head)
    merged_head = git.merge_commit(
        first=mixed_rename.commits.end_commits.head,
        second=base_branch,
        message="Merge the base branch",
    )
    payload_pull_request = mixed_rename.pull_request
    changes = replace(
        mixed_rename,
        pull_request=replace(
            payload_pull_request,
            tips=replace(
                payload_pull_request.tips,
                base=replace(payload_pull_request.tips.base, commit=base_branch),
            ),
        ),
        commits=replace(
            mixed_rename.commits,
            end_commits=replace(mixed_rename.commits.end_commits, head=merged_head),
        ),
    )
    with pytest.raises(BaseBranchMergedError):
        MechanicalSplitter(git=git).split(changes=changes)


# %% the summary


def sample_reference(split: MechanicalSplit) -> PullRequestReference:
    """
    :param split: The split of a sample pull request.
    :return: That pull request, on the repository it is opened on.
    """
    return PullRequestReference(
        repository=SAMPLE_REPOSITORY, number=split.pull_request.number
    )


def test_the_description_gains_the_summary_of_the_mechanical_commit(
    edited_move_split: MechanicalSplit,
):
    """
    The section summarises the first commit and links the second.
    """
    reference = sample_reference(edited_move_split)
    description = PullRequestDescription(
        text=edited_move_split.description(reference=reference)
    )
    section = description.section(heading=MaintenanceText.MECHANICAL_CHANGES_HEADING)
    assert MechanicalSummary().render(outcome=edited_move_split.outcome) in section
    assert reference.commit_url(commit=edited_move_split.remaining_commit) in section


def test_the_summary_names_each_rename_and_move(sample_triage: TriageOutcome):
    """
    The summary lists an old identifier beside its new one, a moved file's path rename
    left to the move, and a moved file with the path it came from.
    """
    table_rows = [
        line
        for line in MechanicalSummary().render(outcome=sample_triage).splitlines()
        if line.startswith("| `")
    ]

    assert "| `old_name` | `new_name` |" in table_rows
    assert "| `package/constants.py` (from `constants.py`) | move |" in table_rows
    assert "| `helpers.py` | rename |" in table_rows


def test_summarising_again_replaces_the_section(edited_move_split: MechanicalSplit):
    """
    The description holds the section once, however often it is split.
    """
    reference = sample_reference(edited_move_split)
    once = edited_move_split.description(reference=reference)
    pull_request = replace(edited_move_split.pull_request, description=once)
    again = replace(edited_move_split, pull_request=pull_request).description(
        reference=reference
    )
    assert again == once


# %% replacing the branch


@pytest.fixture
def published_branch(
    scratch_repository: ScratchRepository,
    edited_move: PullRequestChanges,
    tmp_path: Path,
) -> Path:
    """
    :return: A bare repository whose branch of the pull request points at its head.
    """
    remote = tmp_path / "published.git"
    scratch_repository.run_git(
        GitSubcommand.INITIALIZE, GitOption.QUIET, GitOption.BARE, remote.as_posix()
    )
    scratch_repository.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        remote.as_posix(),
        f"{edited_move.commits.end_commits.head.object_hash}:{ReferenceNamespace.BRANCHES}/"
        f"{edited_move.pull_request.tips.head.branch}",
    )
    return remote


def test_publishing_replaces_the_pull_request_branch(
    scratch_repository: ScratchRepository,
    edited_move: PullRequestChanges,
    edited_move_split: MechanicalSplit,
    published_branch: Path,
):
    """
    The branch points at the second commit.
    """
    edited_move_split.publish(
        git=scratch_repository.git, location=published_branch.as_posix()
    )
    branch = (
        f"{ReferenceNamespace.BRANCHES}/{edited_move.pull_request.tips.head.branch}"
    )
    published = scratch_repository.git.run(
        RemoteSubcommand.LIST_REMOTE, published_branch.as_posix(), branch
    ).split()[0]
    assert published == edited_move_split.remaining_commit.object_hash


def test_a_branch_moved_since_it_was_read_is_not_replaced(
    scratch_repository: ScratchRepository,
    edited_move: PullRequestChanges,
    edited_move_split: MechanicalSplit,
    published_branch: Path,
):
    """
    A push that would drop a commit nobody has triaged is refused.
    """
    scratch_repository.run_git(
        RemoteSubcommand.PUSH,
        GitOption.QUIET,
        GitOption.FORCE,
        published_branch.as_posix(),
        f"{edited_move.commits.end_commits.base.object_hash}:{ReferenceNamespace.BRANCHES}/"
        f"{edited_move.pull_request.tips.head.branch}",
    )
    with pytest.raises(GitCommandFailed):
        edited_move_split.publish(
            git=scratch_repository.git, location=published_branch.as_posix()
        )


# %% the proof


def test_a_commit_the_triage_cannot_prove_mechanical_is_refused(
    scratch_repository: ScratchRepository, edited_move: PullRequestChanges
):
    """
    The pull request's head rewords a docstring, which is not mechanical.
    """
    triager = PullRequestTriager().file_triager(changes=edited_move)
    with pytest.raises(UnprovenSplitError):
        MechanicalSplitter.prove(
            changes=edited_move,
            mechanical_commit=edited_move.commits.end_commits.head,
            triager=triager,
        )
