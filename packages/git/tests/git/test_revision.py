"""
Tests for the two kinds of revision: a commit, and an expression git resolves to one.
"""

from __future__ import annotations

import pytest

from basstler.git.commit import GitCommit
from basstler.git.revision import Revision, UnresolvedRevision

from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler_testing.constants.stack import StackBranch
from basstler_testing.fork_checkout import ForkCheckout

# %% telling the two kinds apart


def test_a_commit_and_an_expression_of_the_same_text_are_different_revisions() -> None:
    """
    Text that happens to be a hash is not yet known to name a commit.
    """
    object_hash = "0123456789abcdef0123456789abcdef01234567"

    assert GitCommit(object_hash=object_hash) != UnresolvedRevision(
        expression=object_hash
    )


# %% resolving a revision


@pytest.mark.parametrize(
    "revision",
    [
        pytest.param(UnresolvedRevision.head, id="what is checked out"),
        pytest.param(UnresolvedRevision(expression=StackBranch.PARENT), id="a branch"),
    ],
)
def test_a_revision_resolves_to_the_commit_it_names(
    fork_checkout: ForkCheckout, revision: Revision
) -> None:
    """
    A branch that is checked out and ``HEAD`` name the same commit.
    """
    commit = fork_checkout.branch_from(
        name=StackBranch.PARENT, start_point=StackBranch.BASE
    )

    assert fork_checkout.git.commit_at(revision=revision) == commit


def test_a_commit_resolves_to_itself(fork_checkout: ForkCheckout) -> None:
    """
    Resolving what is resolved already changes nothing.
    """
    commit = fork_checkout.git.commit_at(revision=UnresolvedRevision.head)

    assert fork_checkout.git.commit_at(revision=commit) == commit


@pytest.mark.parametrize(
    "revision",
    [
        pytest.param(UnresolvedRevision(expression="no-such-branch"), id="a branch"),
        pytest.param(GitCommit(object_hash="1" * 40), id="a commit"),
    ],
)
def test_a_revision_the_repository_lacks_names_no_commit(
    fork_checkout: ForkCheckout, revision: Revision
) -> None:
    """
    A well-formed hash is no commit where the repository does not hold it.
    """
    assert fork_checkout.git.commit_or_none(revision=revision) is None


def test_an_annotated_tag_resolves_to_the_commit_it_marks(
    fork_checkout: ForkCheckout,
) -> None:
    """
    An annotated tag is an object of its own, whose hash is not the commit's.
    """
    commit = fork_checkout.git.commit_at(revision=UnresolvedRevision.head)
    fork_checkout.run_git(
        GitSubcommand.TAG, GitOption.ANNOTATE, GitOption.MESSAGE, "a release", "a-tag"
    )

    assert (
        fork_checkout.git.commit_at(revision=UnresolvedRevision(expression="a-tag"))
        == commit
    )
