"""
Tests for review_criteria/evidence.py: reading the comment a criterion's evidence links
to.
"""

from __future__ import annotations

import pytest

from basstler.review_criteria.evidence import CommentLink
from basstler.review_criteria.exceptions import MalformedCommentLinkError

from basstler_testing.upstream_reviews.recorded_rest_pull_request import UPSTREAM

# %% the comment's repository


@pytest.mark.parametrize(
    "url",
    [
        pytest.param(
            f"{UPSTREAM.pull_request_url(number=1)}#discussion_r10", id="review comment"
        ),
        pytest.param(
            f"{UPSTREAM.pull_request_url(number=1)}#issuecomment-20",
            id="comment on a pull request",
        ),
        pytest.param(
            f"{UPSTREAM.issue_url(number=3)}#issuecomment-30", id="comment on an issue"
        ),
        pytest.param(
            f"{UPSTREAM.pull_request_url(number=1)}#pullrequestreview-40",
            id="review body",
        ),
    ],
)
def test_a_comment_link_names_the_repository_the_comment_is_in(url):
    """
    A link to a comment on a pull request or an issue reads as that repository's.
    """
    assert CommentLink.from_url(url=url) == CommentLink(
        repository=UPSTREAM, web_url=url
    )


@pytest.mark.parametrize(
    "url",
    [
        pytest.param(UPSTREAM.pull_request_url(number=1), id="no comment anchor"),
        pytest.param(
            f"{UPSTREAM.pull_request_url(number=1)}#diff-abc",
            id="anchored at a file's diff",
        ),
        pytest.param(
            f"{UPSTREAM.pull_request_url(number=1)}#issuecomment-",
            id="no comment number",
        ),
        pytest.param(f"{UPSTREAM.url}/commit/1#r10", id="not an issue or pull request"),
        pytest.param(
            f"{UPSTREAM.pull_request_url(number=1)}/files#r10",
            id="a page within the pull",
        ),
        pytest.param(
            f"https://example.com/{UPSTREAM.full_name}/pull/1#discussion_r10",
            id="not on GitHub",
        ),
        pytest.param("https://github.com/pull/1#discussion_r10", id="no repository"),
    ],
)
def test_a_link_to_no_comment_is_refused(url):
    """
    Only a link to a comment on an issue or pull request counts as evidence.
    """
    with pytest.raises(MalformedCommentLinkError):
        CommentLink.from_url(url=url)
