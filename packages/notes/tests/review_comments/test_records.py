"""
Tests for review_comments/records.py: the saved form of what was said on a pull request.
"""

from __future__ import annotations

from datetime import UTC, datetime

from basstler.github.issue import PostedIssueComment
from basstler.github.repository import HasRepository
from basstler.github.review_models import Author, Review
from basstler.github.states import ReviewState
from basstler.review_comments.records import PullRequestReviewRecord

from basstler_testing.upstream_reviews.recorded_rest_pull_request import (
    NUMBER,
    PULL_REQUEST,
    ROUTE,
    UPSTREAM,
    graphql_reader,
    make_reader,
    pull_request_responses,
)
from basstler_testing.upstream_reviews.replay import RecordedRestResponse

READ_AT = datetime(2026, 8, 6, 12, tzinfo=UTC)
"""
When the recorded pull request is taken to have been read.
"""

REVIEWER = Author(login="first-reviewer")
"""
Whoever submitted the sample reviews.
"""

COMMENT = PostedIssueComment(
    body="Fit to merge.",
    author_login=REVIEWER.login,
    created_at=READ_AT.isoformat(),
)
"""
A comment on the pull request itself.
"""


def review(state: ReviewState, body: str) -> Review:
    """
    :param state: The verdict submitted.
    :param body: The text submitted with it.
    :return: The review.
    """
    return Review(
        author=REVIEWER, state=state, body=body, submitted_at=READ_AT.isoformat()
    )


# %% threads by id


def test_each_thread_is_kept_under_the_id_of_its_first_comment():
    """
    The id the REST route lists first for each thread keys it.
    """
    threads = make_reader(pull_request_responses()).read_review_threads(
        pull_request_number=NUMBER
    )

    record = PullRequestReviewRecord.from_threads(
        pull_request=PULL_REQUEST, threads=threads, read_at=READ_AT
    )

    assert record.threads == dict(
        zip(
            [
                entry["comment_ids"][0]
                for entry in RecordedRestResponse.REVIEW_THREADS.load()
            ],
            threads,
            strict=True,
        )
    )


def test_a_thread_is_kept_under_the_same_id_whichever_reader_read_it():
    """
    A session reads over REST and a runner over GraphQL; both save a thread alike.
    """
    over_rest = PullRequestReviewRecord.from_threads(
        pull_request=PULL_REQUEST,
        threads=make_reader(pull_request_responses()).read_review_threads(
            pull_request_number=NUMBER
        ),
        read_at=READ_AT,
    )
    over_graphql = PullRequestReviewRecord.from_threads(
        pull_request=PULL_REQUEST,
        threads=graphql_reader().read_review_threads(pull_request_number=NUMBER),
        read_at=READ_AT,
    )

    assert list(over_rest.threads) == list(over_graphql.threads)


def test_a_thread_whose_comments_are_all_gone_is_left_out():
    """
    A thread with no comment left has nothing to save.
    """
    responses = pull_request_responses()
    threads = RecordedRestResponse.REVIEW_THREADS.load()
    threads[0]["comment_ids"] = [1]
    responses[ROUTE.review_threads(number=NUMBER)] = threads

    record = PullRequestReviewRecord.from_threads(
        pull_request=PULL_REQUEST,
        threads=make_reader(responses).read_review_threads(pull_request_number=NUMBER),
        read_at=READ_AT,
    )

    assert list(record.threads) == [entry["comment_ids"][0] for entry in threads[1:]]


# %% reviews


def test_a_review_without_a_text_or_a_verdict_is_left_out():
    """
    GitHub files such a review for each reply in a thread, which the thread holds.
    """
    with_text = review(ReviewState.COMMENTED, "A few naming things.")
    with_verdict = review(ReviewState.CHANGES_REQUESTED, "")
    of_a_reply = review(ReviewState.COMMENTED, "")

    record = PullRequestReviewRecord.from_threads(
        pull_request=PULL_REQUEST,
        threads=[],
        read_at=READ_AT,
        reviews=[with_text, of_a_reply, with_verdict],
    )

    assert record.reviews == [with_text, with_verdict]


# %% the saved form


def test_a_record_saved_without_its_comments_states_still_reads():
    """
    The records saved so far hold submitted comments only and name no state.
    """
    record = PullRequestReviewRecord.from_threads(
        pull_request=PULL_REQUEST,
        threads=make_reader(pull_request_responses()).read_review_threads(
            pull_request_number=NUMBER
        ),
        read_at=READ_AT,
    )
    saved = record.to_json()
    for thread in saved["threads"].values():
        for comment in thread["comments"]:
            comment.pop("state", None)

    assert (
        PullRequestReviewRecord.from_json(
            data=saved, read=HasRepository(repository=UPSTREAM)
        )
        == record
    )


def test_a_record_reads_back_from_its_saved_form_in_its_repository():
    """
    The saved form names the pull request by number; its repository is the notes'.
    """
    record = PullRequestReviewRecord.from_threads(
        pull_request=PULL_REQUEST,
        threads=make_reader(pull_request_responses()).read_review_threads(
            pull_request_number=NUMBER
        ),
        read_at=READ_AT,
        reviews=[review(ReviewState.CHANGES_REQUESTED, "A few naming things.")],
        comments=[COMMENT],
    )

    assert (
        PullRequestReviewRecord.from_json(
            data=record.to_json(), read=HasRepository(repository=UPSTREAM)
        )
        == record
    )


def test_a_record_read_without_reviews_and_comments_says_they_were_not_collected():
    """
    Nothing collected is written as null, which an empty list, nobody having said
    anything, is not.
    """
    not_collected = PullRequestReviewRecord.from_threads(
        pull_request=PULL_REQUEST, threads=[], read_at=READ_AT
    ).to_json()
    nothing_said = PullRequestReviewRecord.from_threads(
        pull_request=PULL_REQUEST, threads=[], read_at=READ_AT, reviews=[], comments=[]
    ).to_json()

    assert [
        (record["reviews"], record["comments"])
        for record in (not_collected, nothing_said)
    ] == [(None, None), ([], [])]


def test_a_record_saved_before_reviews_and_comments_were_kept_has_neither_collected():
    """
    Records already in the notes hold neither key.
    """
    record = PullRequestReviewRecord.from_threads(
        pull_request=PULL_REQUEST, threads=[], read_at=READ_AT
    )
    saved = {
        key: value
        for key, value in record.to_json().items()
        if key in {"number", "read_at", "threads"}
    }

    read_back = PullRequestReviewRecord.from_json(
        data=saved, read=HasRepository(repository=UPSTREAM)
    )

    assert (read_back.reviews, read_back.comments) == (None, None)


def test_a_record_was_read_since_an_update_no_later_than_its_read():
    """
    An update at the moment of the read counts as read.
    """
    record = PullRequestReviewRecord.from_threads(
        pull_request=PULL_REQUEST, threads=[], read_at=READ_AT
    )

    assert [
        record.was_read_since(update=datetime(2026, 8, 6, hour, tzinfo=UTC))
        for hour in (11, 12, 13)
    ] == [True, True, False]
