"""
Tests for review_comments/owner_words.py: collecting the words the owner wrote on a pull
request beyond its review threads, told apart from the words of a session posted under
the same login.
"""

from __future__ import annotations

import pytest

from basstler.github.repository import PullRequestReference
from basstler.review_comments.owner_words import (
    OwnerWord,
    OwnerWordsReader,
    OwnerWordSource,
    SessionFooter,
)

from basstler_testing.github.posts import SummaryAndDetailsPost
from basstler_testing.github.recorded_client import RecordedGitHubClient
from basstler_testing.upstream_reviews.recorded_rest_pull_request import (
    NUMBER,
    PULL_REQUEST,
    ROUTE,
    make_reader,
    pull_request_responses,
)

OWNER = "the-owner"
"""
The login the owner and every session of the owner write under.
"""

OTHER_REVIEWER = "another-reviewer"
"""
Someone who is not the owner.
"""

WRITTEN_AT = "2026-08-06T09:15:00Z"
"""
When every sample was written.
"""


def review(login: str, body: str) -> dict:
    """
    :param login: Who submitted the review.
    :param body: Its summary text.
    :return: The review, as REST lists it.
    """
    return {
        "user": {"login": login},
        "state": "COMMENTED",
        "body": body,
        "submitted_at": WRITTEN_AT,
    }


def comment(login: str, body: str) -> dict:
    """
    :param login: Who posted the comment.
    :param body: Its Markdown.
    :return: The comment, as the issue-comments listing returns it.
    """
    return {"user": {"login": login}, "body": body, "created_at": WRITTEN_AT}


def reader(
    reviews: list[dict],
    comments: list[dict],
    pull_request: PullRequestReference,
    owner_login: str = OWNER,
) -> OwnerWordsReader:
    """
    :param reviews: The pull request's reviews, on one page.
    :param comments: Its comments, on one page.
    :param pull_request: The pull request the comments are listed under.
    :param owner_login: The login the reader takes for the owner's.
    :return: A reader of the owner's words over them.
    """
    return paged_reader([reviews], [comments], pull_request, owner_login)


def paged_reader(
    review_pages: list[list[dict]],
    comment_pages: list[list[dict]],
    pull_request: PullRequestReference,
    owner_login: str = OWNER,
) -> OwnerWordsReader:
    """
    :param review_pages: The pages the pull request's reviews are listed in.
    :param comment_pages: The pages its comments are listed in.
    :param pull_request: The pull request the comments are listed under.
    :param owner_login: The login the reader takes for the owner's.
    :return: A reader of the owner's words over them.
    """
    responses = pull_request_responses() | {ROUTE.reviews(NUMBER): review_pages}
    github = RecordedGitHubClient(
        pages={pull_request.repository.issue_comments_path(NUMBER): comment_pages}
    )
    return OwnerWordsReader(owner_login, make_reader(responses), github)


# %% whose words


def test_a_review_body_the_owner_wrote_is_an_owner_word():
    words = reader([review(OWNER, "why does None go to Max?")], [], PULL_REQUEST).read(
        PULL_REQUEST
    )

    assert words == [
        OwnerWord(
            PULL_REQUEST,
            OwnerWordSource.REVIEW_BODY,
            "why does None go to Max?",
            WRITTEN_AT,
        )
    ]


def test_a_comment_the_owner_wrote_is_an_owner_word():
    words = reader([], [comment(OWNER, "opus medium")], PULL_REQUEST).read(PULL_REQUEST)

    assert words == [
        OwnerWord(
            PULL_REQUEST,
            OwnerWordSource.PULL_REQUEST_COMMENT,
            "opus medium",
            WRITTEN_AT,
        )
    ]


def test_another_reviewers_words_are_no_owner_word():
    words = reader(
        [review(OTHER_REVIEWER, "nit")], [comment(OTHER_REVIEWER, "nit")], PULL_REQUEST
    ).read(PULL_REQUEST)

    assert words == []


def test_a_review_with_no_body_has_no_words():
    assert reader([review(OWNER, "")], [], PULL_REQUEST).read(PULL_REQUEST) == []


# %% a session's words under the owner's login


@pytest.mark.parametrize(
    "body",
    [
        f"The judge found it fit.\n\n---\n{SessionFooter.GENERATED_BY_CLAUDE_CODE}",
        SummaryAndDetailsPost(summary="Fit.").markdown,
    ],
    ids=["generated footer", "post marker"],
)
def test_a_session_comment_under_the_owners_login_is_no_owner_word(body):
    assert reader([], [comment(OWNER, body)], PULL_REQUEST).read(PULL_REQUEST) == []


def test_a_session_review_body_under_the_owners_login_is_no_owner_word():
    body = f"Fit.\n\n---\n{SessionFooter.GENERATED_BY_CLAUDE_CODE}"

    assert reader([review(OWNER, body)], [], PULL_REQUEST).read(PULL_REQUEST) == []


def test_the_owner_words_keep_their_order_reviews_then_comments():
    words = reader(
        [review(OWNER, "first")], [comment(OWNER, "second")], PULL_REQUEST
    ).read(PULL_REQUEST)

    assert [word.text for word in words] == ["first", "second"]


# %% the edges, each with the direction it fails to


@pytest.mark.parametrize(
    ("body", "is_kept"),
    [
        ("Fit.\n\n_Generated by [Claude Code](https://claude.ai/code)_", False),
        ("Fit.\n\nWritten by [Claude Code](https://claude.ai/code/routines)", False),
        ("Fit.\n\n_Generated by [Claude](https://claude.com/claude-code)_", False),
        (
            "Fit.\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)",
            False,
        ),
        ("Fit.\n\nhttps://claude.ai/code/session_01Ab-c", False),
        ("Fit.\n\nhttps://example.com/not-claude", True),
    ],
    ids=[
        "the usual footer",
        "another wording, one link",
        "another wording, the other link",
        "the other footer form",
        "a session link alone",
        "a link to somewhere else",
    ],
)
def test_a_body_with_a_link_into_claude_code_is_a_sessions_not_the_owners(
    body, is_kept
):
    words = reader([], [comment(OWNER, body)], PULL_REQUEST).read(PULL_REQUEST)

    assert [word.text for word in words] == ([body] if is_kept else [])


@pytest.mark.parametrize(
    "prefix", ["\n", " ", "\n\n  "], ids=["blank line", "space", "blank lines, spaces"]
)
def test_a_post_marker_after_blank_space_still_marks_a_session_post(prefix):
    body = prefix + SummaryAndDetailsPost(summary="Fit.").markdown

    assert reader([], [comment(OWNER, body)], PULL_REQUEST).read(PULL_REQUEST) == []


def test_the_comments_of_every_page_are_read():
    words = paged_reader(
        [[]], [[comment(OWNER, "first")], [comment(OWNER, "second")]], PULL_REQUEST
    ).read(PULL_REQUEST)

    assert [word.text for word in words] == ["first", "second"]


def test_the_reviews_of_every_page_are_read():
    words = paged_reader(
        [[review(OWNER, "first")], [review(OWNER, "second")]], [[]], PULL_REQUEST
    ).read(PULL_REQUEST)

    assert [word.text for word in words] == ["first", "second"]


def test_a_login_differing_only_in_letter_case_is_the_owner():
    words = reader(
        [review(OWNER.upper(), "kept")],
        [comment(OWNER.title(), "also kept")],
        PULL_REQUEST,
    ).read(PULL_REQUEST)

    assert [word.text for word in words] == ["kept", "also kept"]
