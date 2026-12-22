"""
Tests for review_judge/review_posts.py: what GitHub's listings hold of a review.
"""

from __future__ import annotations

from typing import Any

from basstler.review_judge.review_posts import ReviewerRole, ReviewPostReader
from basstler.upstream_reviews.readers import UpstreamRestRoute
from basstler_testing.github.recorded_client import RecordedGitHubClient

from .samples import FIRST_WRITTEN_AT, OTHER_REVIEWER, OWNER, REPOSITORY, pull_request

READER = ReviewPostReader(RecordedGitHubClient(), REPOSITORY)
"""
Builds the paths of the sample repository.
"""

HASH = "a" * 40
"""
The commit reviewed.
"""


def posted(anchor: str, body: str | None, **values: Any) -> dict[str, Any]:
    """
    :param anchor: Where on the page it is shown.
    :param body: Its text.
    :param values: What its listing adds.
    :return: A post of the owner's, as REST lists it.
    """
    return {
        "html_url": f"{pull_request().url}#{anchor}",
        "user": {"login": OWNER.login},
        "body": body,
        "created_at": FIRST_WRITTEN_AT.isoformat(),
        **values,
    }


def line_comment(identifier: int, answered: int | None = None) -> dict[str, Any]:
    """
    :param identifier: Its id.
    :param answered: The id of the comment it answers, left out for an opening one.
    :return: A comment on a line, as REST lists it.
    """
    answers = {} if answered is None else {"in_reply_to_id": answered}
    return posted(
        f"discussion_r{identifier}",
        "why?",
        id=identifier,
        path="pipe.py",
        diff_hunk="+size: int",
        original_commit_id=HASH,
        **answers,
    )


def test_every_place_the_owner_can_write_in_is_read():
    """
    A pull request found in both searches is read once; a verdict without words is no
    post.
    """
    number = pull_request().number
    route = UpstreamRestRoute(REPOSITORY)
    submitted = {"submitted_at": FIRST_WRITTEN_AT.isoformat(), "commit_id": HASH}
    github = RecordedGitHubClient(
        responses={
            route.pull_request(number): {
                "user": {"login": OTHER_REVIEWER.login},
                "additions": 300,
                "deletions": 200,
            }
        },
        pages={
            **{
                READER.search_path(OWNER, role): [{"items": [{"number": number}]}]
                for role in ReviewerRole
            },
            route.review_comments(number): [
                [line_comment(1), line_comment(2), line_comment(3, answered=1)]
            ],
            route.reviews(number): [
                [
                    posted("pullrequestreview-5", "Two registries?", **submitted),
                    posted("pullrequestreview-6", "", **submitted),
                ]
            ],
            REPOSITORY.issue_comments_path(number): [
                [posted("issuecomment-7", "When not to use it?")]
            ],
        },
    )
    [posts] = ReviewPostReader(github, REPOSITORY).read_reviewed_by(OWNER)
    assert posts.change.changed_line_count == 500
    assert [[comment.identifier for comment in thread] for thread in posts.threads] == [
        [1, 3],
        [2],
    ]
    assert [(post.body, post.commit_hash) for post in posts.on_whole_change] == [
        ("Two registries?", HASH),
        ("When not to use it?", None),
    ]
