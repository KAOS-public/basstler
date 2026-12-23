"""
Tests for github/timestamp.py: writing a moment as GitHub writes it.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from basstler.github.issue import PostedIssueComment

# %% a moment outside UTC


def test_a_comment_posted_outside_utc_is_written_with_its_moment_in_utc():
    """
    A comment's time ends in ``Z``, so it is written in UTC whichever offset it is held
    in.
    """
    posted = PostedIssueComment(
        body="Looks good",
        author_login="octocat",
        created_at=datetime(2026, 8, 1, 2, tzinfo=timezone(offset=timedelta(hours=2))),
    )

    assert posted.formatted() == "[octocat @ 2026-08-01T00:00:00Z]\nLooks good"
    assert PostedIssueComment.from_json(data=posted.to_json()) == posted
