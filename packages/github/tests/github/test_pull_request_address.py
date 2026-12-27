"""
Tests for reading a pull request from the address of its page.
"""

from __future__ import annotations

import pytest

from basstler.github.exceptions import MalformedPullRequestAddressError
from basstler.github.repository import PullRequestReference, Repository


def test_a_pull_request_is_read_from_its_page():
    """
    Its repository and its number.
    """
    reference = PullRequestReference(
        repository=Repository(owner="owner", name="repo"), number=41
    )

    assert PullRequestReference.from_url(url=reference.url) == reference


def test_an_issues_page_is_no_pull_request():
    """
    It is refused.
    """
    repository = Repository(owner="owner", name="repo")

    with pytest.raises(MalformedPullRequestAddressError):
        PullRequestReference.from_url(url=repository.issue_url(number=4))
