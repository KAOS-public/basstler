"""
Tests for review_judge/owner_comments.py: the points the owner raised in review threads,
apart from what sessions post under the owner's login.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from basstler.review_judge.owner_comments import OwnerCommentReader

from .samples import (
    FIRST_WRITTEN_AT,
    OTHER_REVIEWER,
    OWNER,
    SESSION_FOOTER,
    record,
    thread,
)

READER = OwnerCommentReader(OWNER)
"""
Reads the points of the samples' owner.
"""

# %% whose words


def test_a_thread_the_owner_opened_is_one_comment():
    """
    The comment holds the owner's words and where they are read.
    """
    [comment] = READER.comments_of(record(thread(10, (OWNER, "timedelta?"))))

    assert comment.text == "timedelta?"
    assert comment.link.web_url.endswith("#discussion_r10")
    assert comment.follow_ups == ()


def test_what_the_owner_adds_later_in_the_thread_follows_the_comment():
    """
    A session's answer in between is left out.
    """
    [comment] = READER.comments_of(
        record(
            thread(
                10,
                (OWNER, "timedelta?"),
                (OWNER, f"Done.{SESSION_FOOTER}"),
                (OWNER, "and rename it to longest_wait"),
            )
        )
    )

    assert comment.follow_ups == ("and rename it to longest_wait",)


def test_a_reply_naming_a_commit_is_a_session_reporting_its_fix():
    """
    Some sessions answered without their footer; the owner never names a commit.
    """
    [comment] = READER.comments_of(
        record(thread(10, (OWNER, "timedelta?"), (OWNER, "Fixed in 42ecb6c4.")))
    )

    assert comment.follow_ups == ()


def test_a_comment_the_owner_adds_to_another_persons_thread_is_read():
    """
    The owner's own first words in a thread are the point, whoever opened it.
    """
    [comment] = READER.comments_of(
        record(thread(10, (OTHER_REVIEWER, "nit"), (OWNER, "no, keep it")))
    )

    assert comment.text == "no, keep it"


@pytest.mark.parametrize(
    "words",
    [(OTHER_REVIEWER, "nit"), (OWNER, f"I found this.{SESSION_FOOTER}")],
    ids=["another reviewer", "a session"],
)
def test_a_thread_without_the_owners_own_words_holds_no_comment(words):
    """
    Nobody else's words are taken for the owner's.
    """
    assert READER.comments_of(record(thread(10, words))) == []


# %% when


def test_only_words_written_before_the_given_time_are_read():
    """
    What the owner wrote later never reaches a judge being tested on it.
    """
    two_days = record(
        thread(10, (OWNER, "first"), (OWNER, "an hour later")),
        thread(
            20,
            (OWNER, "next day"),
            first_written_at=FIRST_WRITTEN_AT + timedelta(days=1),
        ),
    )

    [comment] = READER.comments_of(
        two_days, before=FIRST_WRITTEN_AT + timedelta(minutes=30)
    )

    assert (comment.text, comment.follow_ups) == ("first", ())


# %% what prompted it


@pytest.mark.parametrize(
    ("text", "is_prompted"),
    [
        ("On the statement of step 9:\n> Is it public?\n\ngood question", True),
        ("On the page of step 31:\n> Why not map it?\n\ncheck this", True),
        ("**Finding, accepted by the reviewer: please fix it**", True),
        ("why is this public?", False),
    ],
)
def test_a_comment_the_review_page_worded_is_told_apart(text, is_prompted):
    """
    The owner took such a point on without raising it alone.
    """
    [comment] = READER.comments_of(record(thread(10, (OWNER, text))))

    assert comment.is_prompted is is_prompted


# %% the code it was written on


def test_the_code_shown_with_a_comment_ends_at_the_line_it_is_on():
    """
    GitHub ends a hunk at the commented line.
    """
    hunk = "@@ -1,3 +1,3 @@\n line one\n line two\n+line three"

    [comment] = READER.comments_of(
        record(thread(10, (OWNER, "why?"), quoted_code=hunk))
    )

    assert comment.last_quoted_lines(2) == " line two\n+line three"
