"""
The decisions the owner took on a pull request, as GitHub keeps them.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.github.account import GitHubAccount
from basstler.github.client import GitHubReader
from basstler.github.issue import PostedIssueComment
from basstler.github.repository import PullRequestReference


@dataclass(frozen=True)
class ReviewedPullRequestReader:
    """
    Reads the records of the decisions the owner took.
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
