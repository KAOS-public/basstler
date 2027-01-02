"""
The two branches a pull request joins, and the listing of the pull requests between
them.
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.git.branch import Branch
from basstler.github.pull_request_ends import PullRequestEnds
from basstler.github.repository import Repository
from basstler.github.repository_access import ListingParameter, PullRequestListState

# %% the ends

REPOSITORY = Repository(owner="an-owner", name="a-project")
"""
The repository the pull requests are opened on.
"""

ENDS = PullRequestEnds(
    base=Branch(repository=REPOSITORY, name="main"),
    head=Branch(
        repository=Repository(owner="a-forker", name=REPOSITORY.name), name="topic"
    ),
)
"""
A branch of a fork, proposed to the repository's ``main``.
"""


def test_the_ends_compare_their_head_with_their_base():
    """
    The ends compare their head with their base.
    """
    assert ENDS.compare_url == REPOSITORY.compare_url(base=ENDS.base, head=ENDS.head)


# %% listing the pull requests between them


def test_the_listing_between_the_ends_filters_on_both():
    """
    The listing between the ends filters on both.
    """
    address = urlsplit(PullRequestListState.OPEN.path_between(ends=ENDS))
    query = parse_qs(address.query)
    assert (
        address.path,
        query[ListingParameter.HEAD],
        query[ListingParameter.BASE],
    ) == (
        REPOSITORY.pull_requests_path,
        [ENDS.head.repository.branch_label(branch=ENDS.head)],
        [ENDS.base.name],
    )


def test_a_listing_on_a_repository_filters_only_on_the_state():
    """
    A listing on a repository filters only on the state.
    """
    query = parse_qs(
        urlsplit(PullRequestListState.OPEN.path_on(repository=REPOSITORY)).query
    )
    assert (ListingParameter.HEAD in query, query[ListingParameter.STATE]) == (
        False,
        [PullRequestListState.OPEN.state_parameter_value],
    )


def test_the_listing_from_a_branch_filters_on_its_label_only():
    """
    A listing from one branch names it by its ``owner:branch`` label and no base.
    """
    head = ENDS.head
    address = urlsplit(PullRequestListState.CLOSED.path_from(head=head))
    query = parse_qs(address.query)
    assert (
        address.path,
        query[ListingParameter.HEAD],
        query[ListingParameter.STATE],
        ListingParameter.BASE in query,
    ) == (
        head.repository.pull_requests_path,
        [head.repository.branch_label(branch=head)],
        [PullRequestListState.CLOSED.state_parameter_value],
        False,
    )


def test_the_listing_onto_a_branch_filters_on_its_name_only():
    """
    A listing onto one branch names it by its name and no head.
    """
    base = ENDS.base
    address = urlsplit(PullRequestListState.OPEN.path_onto(base=base))
    query = parse_qs(address.query)
    assert (
        address.path,
        query[ListingParameter.BASE],
        ListingParameter.HEAD in query,
    ) == (
        base.repository.pull_requests_path,
        [base.name],
        False,
    )
