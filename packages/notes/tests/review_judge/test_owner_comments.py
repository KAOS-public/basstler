"""
Tests for review_judge/owner_comments.py: the points the owner raised in reviews, apart
from what sessions post under the owner's login.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from basstler.review_judge.owner_comments import ChangeSize, OwnerCommentReader

from .samples import (
    FIRST_WRITTEN_AT,
    OTHER_REVIEWER,
    OWNER,
    SESSION_FOOTER,
    comment_below,
    record,
    review_body,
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


# %% the whole change


def test_what_the_owner_writes_on_the_whole_change_is_a_point_without_a_file():
    """
    In a big review, the point about the design is often in the body of the review.
    """
    comments = READER.comments_of(
        record(
            on_whole_change=(
                review_body(80, OWNER, "Is this a second registry?"),
                comment_below(90, OWNER, "Say when not to use it"),
                review_body(81, OTHER_REVIEWER, "Looks good"),
                comment_below(91, OWNER, f"Done.{SESSION_FOOTER}"),
            )
        )
    )
    assert [(comment.text, comment.path) for comment in comments] == [
        ("Is this a second registry?", ""),
        ("Say when not to use it", ""),
    ]


# %% whose work


def test_a_review_says_whether_the_owner_opened_the_pull_request():
    """
    A concern raised on other people's work is counted apart from one on the owner's.
    """
    opened = thread(10, (OWNER, "timedelta?"))
    [on_others, on_own] = [
        READER.review_in(record(opened, opened_by=account))
        for account in (OTHER_REVIEWER, OWNER)
    ]
    assert (on_others.is_own_work, on_own.is_own_work) == (False, True)


def test_an_answer_to_a_reviewer_of_the_owners_work_is_no_point():
    """
    There the owner defends the change instead of judging it.
    """
    answered = record(
        thread(10, (OTHER_REVIEWER, "why?"), (OWNER, "as the base does it")),
        opened_by=OWNER,
    )
    assert READER.review_in(answered) is None


# %% which commit


def test_the_points_at_the_first_commit_leave_out_those_on_the_answer_to_them():
    """
    A comment below the pull request names no commit, and counts by when it was written.
    """
    later = FIRST_WRITTEN_AT + timedelta(days=1)
    review = READER.review_in(
        record(
            thread(10, (OWNER, "first")),
            thread(
                20,
                (OWNER, "on the answer"),
                commit_hash="b" * 40,
                first_written_at=later,
            ),
            on_whole_change=(
                comment_below(90, OWNER, "with it"),
                comment_below(91, OWNER, "after it", later + timedelta(days=1)),
            ),
        )
    )
    assert review.first_reviewed_commit == "a" * 40
    assert [comment.text for comment in review.comments_at_first_commit] == [
        "first",
        "with it",
    ]


# %% how big


@pytest.mark.parametrize(
    ("changed_line_count", "size"), [(400, ChangeSize.SMALL), (401, ChangeSize.BIG)]
)
def test_a_change_over_four_hundred_lines_is_big(changed_line_count, size):
    """
    Big reviews are reported apart from small ones.
    """
    assert ChangeSize.from_line_count(changed_line_count) is size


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
