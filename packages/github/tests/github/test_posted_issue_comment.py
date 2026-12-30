"""
Tests for reading the comments GitHub has recorded on an issue or a pull request.
"""

from __future__ import annotations

from basstler.github.issue import PostedIssueComment
from basstler.github.review_models import Author

# %% whose comment it is


def test_a_comment_of_a_deleted_account_is_read_as_the_unknown_author_s():
    """
    GitHub names no user for a comment whose account is gone.
    """
    comment = PostedIssueComment(
        body="Fit to merge.",
        author_login=Author.unknown_login,
        created_at="2026-08-06T11:30:00Z",
    )

    assert PostedIssueComment.from_json(data={**comment.to_json(), "user": None}) == (
        comment
    )
