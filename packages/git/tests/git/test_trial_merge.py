"""
Tests for merging two commits only to see where they conflict, with this git and with
one that merges only in a working tree.
"""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.environment import GitCheckoutVariable
from basstler.git_configuration import (
    GitConfigurationKey,
    NamedConfigurationKey,
)
from basstler.git_option import GitOption
from basstler.git.commands import GitCommandFailed, GitCommandRunner
from basstler.git.environment import GitVariable
from basstler.git.revision import UnresolvedRevision
from basstler.git.trial_merge import TrialMerge, TrialMergeResult
from basstler.git_reference import RevisionSuffix, SymbolicReference
from basstler.git_subcommand import GitSubcommand, WorktreeAction
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import StackBranch
from basstler_testing.executable_stubs import NEEDS_SCRIPT_AS_EXECUTABLE
from basstler_testing.fork_checkout import ForkCheckout
from basstler_testing.git_hooks import GitDirectory
from basstler_testing.scratch_repository import GitHook

# %% what is merged


@pytest.fixture(
    params=[
        "this git",
        pytest.param("git before 2.38", marks=NEEDS_SCRIPT_AS_EXECUTABLE),
    ]
)
def checkout(
    request: pytest.FixtureRequest,
    fork_checkout: ForkCheckout,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> ForkCheckout:
    """
    :return: A checkout whose git is the one the test names, with an empty directory for
        temporary files.
    """
    if request.param == "git before 2.38":
        request.getfixturevalue("old_git")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr("tempfile.tempdir", scratch.as_posix())
    return fork_checkout


def a_conflicting_feature(checkout: ForkCheckout) -> TrialMerge:
    """
    :param checkout: The checkout to build it in, left on the base.
    :return: The merge of a feature into the base, both changing the base's own file.
    """
    shared = checkout.own_file(branch=StackBranch.BASE)
    checkout.commit_on(branch=StackBranch.BASE, name=shared, content="the base's\n")
    checkout.branch_from(name=StackBranch.FEATURE, start_point=f"{StackBranch.BASE}~1")
    checkout.commit_on(
        branch=StackBranch.FEATURE, name=shared, content="the feature's\n"
    )
    checkout.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, StackBranch.BASE)
    return TrialMerge(
        git=checkout.git,
        revisions=BaseAndHead(
            base=UnresolvedRevision(expression=StackBranch.BASE),
            head=UnresolvedRevision(expression=StackBranch.FEATURE),
        ),
    )


THE_CONFLICT = TrialMergeResult(
    is_clean=False, conflicting_paths=(ForkCheckout.own_file(branch=StackBranch.BASE),)
)
"""
What :func:`a_conflicting_feature` gives.
"""


def what_is_left(git: GitCommandRunner) -> tuple[str, str, list[Path]]:
    """
    :param git: The checkout a merge was tried from.
    :return: Its worktrees, its changed files and the temporary files there are.
    """
    scratch = git.working_directory.parent / "scratch"
    return (
        git.run(GitSubcommand.WORKTREE, WorktreeAction.LIST, GitOption.PORCELAIN),
        git.run(GitSubcommand.STATUS, GitOption.PORCELAIN),
        list(scratch.iterdir()),
    )


# %% the result


def test_a_merge_names_the_paths_it_conflicts_in(checkout: ForkCheckout):
    """
    A git that merges only in a working tree names the same.
    """
    assert a_conflicting_feature(checkout).result() == THE_CONFLICT


@pytest.mark.parametrize("head", [StackBranch.FEATURE, StackBranch.BASE])
def test_a_merge_without_a_conflict_is_clean(checkout: ForkCheckout, head: StackBranch):
    """
    Also of a commit the base holds already.
    """
    checkout.branch_from(name=StackBranch.FEATURE, start_point=StackBranch.BASE)
    checkout.commit_on(branch=StackBranch.BASE, name="later", content="later\n")

    merge = TrialMerge(
        git=checkout.git,
        revisions=BaseAndHead(
            base=UnresolvedRevision(expression=StackBranch.BASE),
            head=UnresolvedRevision(expression=head),
        ),
    )

    assert merge.result() == TrialMergeResult(is_clean=True)


def test_a_conflict_in_no_one_file_is_not_clean(checkout: ForkCheckout):
    """
    Here a file is added to a directory whose files the other side moved to two.
    """
    git = checkout.git
    contents = {name: f"{name}\n" * 9 for name in ("one", "two")}
    start = git.commit_files(
        parent=None,
        files={f"old/{name}": text for name, text in contents.items()},
        message="Start",
    )
    moved = git.commit_files(
        parent=None,
        files={f"{name}-moved/{name}": text for name, text in contents.items()},
        message="Move each file",
    )
    split = git.run(
        GitSubcommand.COMMIT_TREE,
        f"{moved}{RevisionSuffix.TREE}",
        GitOption.PARENT,
        str(start),
        GitOption.MESSAGE,
        "Split",
    )
    added = git.commit_files(
        parent=start, files={"old/three": "three\n"}, message="Add a file"
    )

    result = TrialMerge(
        git=git,
        revisions=BaseAndHead(base=UnresolvedRevision(expression=split), head=added),
    ).result()

    assert result == TrialMergeResult(is_clean=False)


@pytest.mark.parametrize("strategy", ["ours", "ort"])
def test_a_merge_does_not_follow_the_configured_strategy(
    checkout: ForkCheckout, strategy: str
):
    """
    One takes the base's side of everything, the other an old git does not have.
    """
    merge = a_conflicting_feature(checkout)
    checkout.run_git(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.PULL_STRATEGY, strategy
    )

    assert merge.result() == THE_CONFLICT


def test_a_merge_of_a_missing_head_is_no_conflict(checkout: ForkCheckout):
    """
    A commit's hash is well-formed also where the commit is not there.
    """
    missing = "1" * len(
        str(
            checkout.git.commit_at(
                revision=UnresolvedRevision(expression=StackBranch.BASE)
            )
        )
    )

    with pytest.raises(GitCommandFailed):
        TrialMerge(
            git=checkout.git,
            revisions=BaseAndHead(
                base=UnresolvedRevision(expression=StackBranch.BASE),
                head=UnresolvedRevision(expression=missing),
            ),
        ).result()


# %% what it leaves alone


def test_a_merge_leaves_the_checkout_as_it_was(checkout: ForkCheckout):
    """
    No worktree is added to it, no file in it changed and no temporary one kept.
    """
    merge = a_conflicting_feature(checkout)
    before = what_is_left(checkout.git)

    merge.result()

    assert what_is_left(checkout.git) == before


def test_a_merge_leaves_the_worktree_git_runs_it_for_as_it_was(
    checkout: ForkCheckout, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """
    Git names that worktree's repository, files and index in the environment of a hook,
    and of an alias.
    """
    merge = a_conflicting_feature(checkout)
    linked = tmp_path / "linked"
    checkout.run_git(
        GitSubcommand.WORKTREE,
        WorktreeAction.ADD,
        GitOption.QUIET,
        GitOption.DETACH,
        linked.as_posix(),
    )
    git = GitCommandRunner(working_directory=linked)
    git_directory = checkout.project_root / ".git" / "worktrees" / linked.name
    before = what_is_left(git)
    monkeypatch.setenv(GitVariable.DIRECTORY, git_directory.as_posix())
    monkeypatch.setenv(GitCheckoutVariable.WORK_TREE, linked.as_posix())
    monkeypatch.setenv(GitVariable.INDEX_FILE, (git_directory / "index").as_posix())

    assert replace(merge, git=git).result() == THE_CONFLICT
    assert what_is_left(git) == before


def test_a_merge_git_refuses_leaves_the_checkout_as_it_was(checkout: ForkCheckout):
    """
    Two histories without a common commit are refused.
    """
    git = checkout.git
    unrelated = git.commit_files(parent=None, files={}, message="Unrelated")
    before = what_is_left(git)

    with pytest.raises(GitCommandFailed):
        TrialMerge(
            git=git,
            revisions=BaseAndHead(
                base=UnresolvedRevision(expression=StackBranch.BASE), head=unrelated
            ),
        ).result()

    assert what_is_left(git) == before


def test_a_merge_of_a_missing_base_leaves_the_checkout_as_it_was(
    checkout: ForkCheckout,
):
    """
    A worktree git could not add leaves no directory behind.
    """
    before = what_is_left(checkout.git)

    with pytest.raises(GitCommandFailed):
        TrialMerge(
            git=checkout.git,
            revisions=BaseAndHead(
                base=UnresolvedRevision(expression="missing"),
                head=UnresolvedRevision(expression=StackBranch.BASE),
            ),
        ).result()

    assert what_is_left(checkout.git) == before


def test_a_merge_runs_no_hook_of_the_checkout(checkout: ForkCheckout):
    """
    A hook may change files anywhere; this one would fail the merge.
    """
    merge = a_conflicting_feature(checkout)
    shutil.copy(
        DatasetLocation.REJECTING_PRE_COMMIT_HOOK,
        checkout.project_root / ".git" / GitDirectory.HOOKS / GitHook.POST_CHECKOUT,
    )

    assert merge.result() == THE_CONFLICT


@pytest.mark.parametrize("command", ["clean", "smudge", "process"])
def test_a_merge_runs_no_filter_of_the_checkout(checkout: ForkCheckout, command: str):
    """
    A filter may change files anywhere; this one would fail the merge.
    """
    merge = a_conflicting_feature(checkout)
    attributes = checkout.project_root / ".git" / "info" / "attributes"
    attributes.parent.mkdir(exist_ok=True)
    TextFile(path=attributes).write(text="* filter=a.dotted.name\n")
    checkout.run_git(
        GitSubcommand.CONFIGURATION, f"filter.a.dotted.name.{command}", "false"
    )
    checkout.run_git(
        GitSubcommand.CONFIGURATION,
        NamedConfigurationKey.FILTER_REQUIRED.key(name="a.dotted.name"),
        "true",
    )

    assert merge.result() == THE_CONFLICT


def test_a_merge_reuses_no_recorded_resolution(checkout: ForkCheckout):
    """
    Resolved the way it was before, a conflict would look like none.
    """
    merge = a_conflicting_feature(checkout)
    checkout.run_git(
        GitSubcommand.CONFIGURATION, GitConfigurationKey.RECORDED_RESOLUTIONS, "true"
    )
    checkout.run_git(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.RECORDED_RESOLUTIONS_STAGED,
        "true",
    )
    checkout.git.attempt(GitSubcommand.MERGE, StackBranch.FEATURE)
    conflicted = checkout.project_root / THE_CONFLICT.conflicting_paths[0]
    TextFile(path=conflicted).write(text="resolved\n")
    checkout.run_git(
        GitSubcommand.COMMIT,
        GitOption.QUIET,
        GitOption.STAGE_TRACKED_CHANGES,
        GitOption.MESSAGE,
        "Resolve it",
    )
    checkout.run_git(
        GitSubcommand.RESET,
        GitOption.QUIET,
        GitOption.HARD,
        f"{SymbolicReference.HEAD}~1",
    )

    assert merge.result() == THE_CONFLICT


def test_a_merge_needs_no_signature(checkout: ForkCheckout):
    """
    A person may have git merge signed commits only.
    """
    merge = a_conflicting_feature(checkout)
    checkout.run_git(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.MERGE_VERIFIES_SIGNATURES,
        "true",
    )

    assert merge.result() == THE_CONFLICT


def test_a_merge_asks_no_file_system_monitor(checkout: ForkCheckout, tmp_path: Path):
    """
    A command the configuration names is a hook too.
    """
    merge = a_conflicting_feature(checkout)
    asked = tmp_path / "asked"
    checkout.run_git(
        GitSubcommand.CONFIGURATION,
        GitConfigurationKey.FILE_SYSTEM_MONITOR,
        f"touch '{asked.as_posix()}'",
    )

    merge.result()

    assert not asked.exists()
