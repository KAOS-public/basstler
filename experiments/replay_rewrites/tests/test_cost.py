"""
Tests reading what the rewrite cost from the measured tables.
"""

from __future__ import annotations

import pytest
from cost import RewriteCost, SparedPullRequest


@pytest.mark.parametrize(
    ("before", "merged", "repeated", "anyway", "left", "spared"),
    [
        pytest.param(0, 3, 0, 0, 0, 3, id="all of it spared"),
        pytest.param(7, 19, 8, 7, 1, 11, id="conflicts before it stay"),
        pytest.param(31, 31, 32, 31, 1, 0, id="repeating it makes one more"),
        pytest.param(5, 8, 3, 3, 0, 5, id="repeating it settles an older one"),
    ],
)
def test_the_files_of_a_pull_request_are_told_apart_by_cause(
    before: int, merged: int, repeated: int, anyway: int, left: int, spared: int
) -> None:
    """
    A file is left from the rewrite, spared, or conflicted before it.
    """
    pull_request = SparedPullRequest(
        number=1, title="", before=before, merged=merged, repeated=repeated
    )
    assert pull_request.anyway == anyway
    assert pull_request.left == left
    assert pull_request.spared == spared


def test_every_conflicting_pull_request_is_stopped_by_one_commit() -> None:
    """
    The commits' first conflicts add up to the pull requests that conflict.
    """
    cost = RewriteCost()
    stopped = [number for commit in cost.commits for number in commit.stopped]
    assert sorted(stopped) == sorted(cost.conflicting)
