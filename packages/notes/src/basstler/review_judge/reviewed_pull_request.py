"""
What GitHub still says of a review the owner made: the commits it was made at, and the
decisions the owner took on the pull request.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from basstler.git.commit import GitCommit
from basstler.github.account import GitHubAccount
from basstler.github.client import GitHubReader
from basstler.github.issue import PostedIssueComment
from basstler.github.repository import PullRequestReference
from basstler.github.rest_models import RestResponse
from basstler.github.web_url import HasWebUrl
from basstler.review_judge.owner_comments import OwnerComment
from basstler.upstream_reviews.readers import UpstreamRestRoute


class CommentedCommit(RestResponse, HasWebUrl):
    """
    A review comment, read for the commit it was written at.
    """

    original_commit_id: str
    """
    The hash of the commit the reviewer was looking at.
    """


@dataclass(frozen=True)
class ReviewedCommit:
    """
    One commit the owner reviewed.
    """

    commit: GitCommit
    """
    The commit.
    """

    comments: tuple[OwnerComment, ...]
    """
    What the owner wrote looking at it, leaving out what was written at later commits.
    """


@dataclass(frozen=True)
class ReviewedPullRequestReader:
    """
    Reads what the threads of a review leave out.
    """

    github: GitHubReader
    """
    Lists a pull request's comments.
    """

    owner: GitHubAccount
    """
    The account the owner and the owner's sessions post under.
    """

    decision_heading: str = "## The user's answer"
    """
    How a post recording decisions the owner took opens.
    """

    def first_reviewed(
        self, pull_request: PullRequestReference, comments: Sequence[OwnerComment]
    ) -> ReviewedCommit:
        """
        :param pull_request: The pull request reviewed.
        :param comments: The owner's comments on it, at least one, oldest first.
        :return: The commit the first of them was written at.
        """
        commits = {
            commented.web_url: commented.original_commit_id
            for commented in map(
                CommentedCommit.from_json,
                self.github.get_entries(
                    UpstreamRestRoute(pull_request.repository).review_comments(
                        pull_request.number
                    )
                ),
            )
        }
        first = commits[comments[0].link.web_url]
        return ReviewedCommit(
            GitCommit(first),
            tuple(
                comment
                for comment in comments
                if commits[comment.link.web_url] == first
            ),
        )

    def decision_records(self, pull_request: PullRequestReference) -> tuple[str, ...]:
        """
        :param pull_request: A pull request.
        :return: The owner's posts on it recording decisions the owner took, oldest
            first.
        """
        posts = map(
            PostedIssueComment.from_json,
            self.github.get_entries(
                pull_request.repository.issue_comments_path(pull_request.number)
            ),
        )
        return tuple(
            post.body
            for post in posts
            if self.owner.is_same_account(GitHubAccount(post.author_login))
            and post.body.startswith(self.decision_heading)
        )
