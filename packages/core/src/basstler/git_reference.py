"""
How git names what its references and revisions lead to.
"""

from __future__ import annotations

from enum import StrEnum

# %% references


class ReferenceNamespace(StrEnum):
    """
    The namespaces git and GitHub keep references under.
    """

    BRANCHES = "refs/heads"
    """
    Every branch of the repository.
    """

    PULL_REQUESTS = "refs/pull"
    """
    The head and merge commits GitHub keeps for every pull request.
    """

    REMOTE_BRANCHES = "refs/remotes"
    """
    The last fetched commit of every remote's branches.
    """

    TAGS = "refs/tags"
    """
    Every tag.
    """


class SymbolicReference(StrEnum):
    """
    The names git gives commits it keeps track of itself.
    """

    FETCH_HEAD = "FETCH_HEAD"
    """
    What the last fetch brought.
    """

    HEAD = "HEAD"
    """
    What is checked out.
    """

    MERGE_HEAD = "MERGE_HEAD"
    """
    What is being merged into the checkout.
    """

    PREVIOUS_BRANCH = "-"
    """
    The branch checked out before the current one.
    """


# %% revisions


class RevisionSuffix(StrEnum):
    """
    What follows a revision to name something it leads to.
    """

    COMMIT = "^{commit}"
    """
    The commit it resolves to, refusing anything that is no commit.
    """

    TREE = "^{tree}"
    """
    The tree of the commit it resolves to.
    """

    UPSTREAM_BRANCH = "@{upstream}"
    """
    The branch the revision's branch tracks, the checked-out one when it stands alone.
    """
