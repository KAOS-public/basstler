"""
Reading what was said on a pull request outside its review threads.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.github.client import GitHubReader
from basstler.github.issue import PostedIssueComment
from basstler.github.repository import PullRequestReference
from basstler.github.rest_models import RestReview
from basstler.upstream_reviews.readers import UpstreamRestRoute


@dataclass(frozen=True, kw_only=True)
class PullRequestDiscussionReader:
    """
    Reads a pull request's submitted reviews and the comments on the pull request
    itself.
    """

    github: GitHubReader
    """
    Lists the pull request's reviews and comments.
    """

    def submitted_reviews(
        self, *, pull_request: PullRequestReference
    ) -> list[RestReview]:
        """
        :param pull_request: The pull request to read.
        :return: Every submitted review on it, oldest first.
        """
        reviews = [
            RestReview.from_json(data=entry)
            for entry in self.github.get_entries(
                path=UpstreamRestRoute(repository=pull_request.repository).reviews(
                    number=pull_request.number
                )
            )
        ]
        return [review for review in reviews if review.submitted_at is not None]

    def comments(
        self, *, pull_request: PullRequestReference
    ) -> list[PostedIssueComment]:
        """
        :param pull_request: The pull request to read.
        :return: Every comment on it, oldest first.
        """
        return [
            PostedIssueComment.from_json(data=entry)
            for entry in self.github.get_entries(
                path=pull_request.repository.issue_comments_path(
                    number=pull_request.number
                )
            )
        ]
