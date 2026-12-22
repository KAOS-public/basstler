"""
Reading the words the owner wrote on a pull request beyond its review threads, apart
from the words of the sessions that post under the owner's login.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from basstler.github.account import GitHubAccount
from basstler.github.client import GitHubReader
from basstler.github.constants import ClaudeCodeSessionLink
from basstler.github.issue import PostedIssueComment
from basstler.github.post import GitHubPost
from basstler.github.repository import PullRequestReference
from basstler.github.rest_models import RestReview
from basstler.upstream_reviews.readers import UpstreamRestRoute

# %% what a session's words carry


class SessionLink(StrEnum):
    """
    The links into Claude Code that every footer a session ends its words with holds.

    .. note:: Any of them anywhere in a text marks it as a session's, even one the owner
        mentions in their own sentence: losing the owner's words is the safe side.
    """

    CODE = "https://claude.ai/code"
    COMMAND_LINE = "https://claude.com/claude-code"
    SESSION = ClaudeCodeSessionLink.URL_PREFIX


# %% the words


class PullRequestWordsSource(StrEnum):
    """
    Where on a pull request some words were written.
    """

    REVIEW_BODY = "review body"
    PULL_REQUEST_COMMENT = "pull request comment"


@dataclass(frozen=True, kw_only=True)
class PullRequestWords:
    """
    Something written on a pull request, outside its review threads.
    """

    pull_request: PullRequestReference
    """
    The pull request it was written on.
    """

    source: PullRequestWordsSource
    """
    Where on the pull request it was written.
    """

    author: GitHubAccount
    """
    The account it was posted under.
    """

    text: str
    """
    The words, as written.
    """

    written_at: datetime
    """
    When they were written.
    """

    @property
    def says_something(self) -> bool:
        """
        Whether the text holds more than blank space.
        """
        return bool(self.text.strip())

    @property
    def is_written_by_session(self) -> bool:
        """
        Whether a session wrote them: the text holds a :class:`SessionLink` or opens
        with a post marker.
        """
        return any(link in self.text for link in SessionLink) or GitHubPost.is_marked(
            markdown=self.text
        )


# %% the reader


@dataclass(frozen=True, kw_only=True)
class OwnerWordsReader:
    """
    Reads what the owner wrote on a pull request in its review bodies and comments.
    """

    owner: GitHubAccount
    """
    The account the owner writes under, which the owner's sessions post under as well.
    """

    github: GitHubReader
    """
    Lists the pull request's reviews and comments.
    """

    def read(self, *, pull_request: PullRequestReference) -> list[PullRequestWords]:
        """
        :param pull_request: The pull request to read.
        :return: The owner's words on it, review bodies first and then comments, each
            oldest first, leaving out what a session wrote and what says nothing.
        """
        return [
            words
            for words in self._review_bodies(pull_request=pull_request)
            + self._comments(pull_request=pull_request)
            if self.owner.is_same_account(other=words.author)
            and words.says_something
            and not words.is_written_by_session
        ]

    def _review_bodies(
        self, *, pull_request: PullRequestReference
    ) -> list[PullRequestWords]:
        """
        :param pull_request: The pull request to read.
        :return: The body of every submitted review on it, oldest first.
        """
        reviews = [
            RestReview.from_json(data=entry)
            for entry in self.github.get_entries(
                path=UpstreamRestRoute(repository=pull_request.repository).reviews(
                    number=pull_request.number
                )
            )
        ]
        return [
            PullRequestWords(
                pull_request=pull_request,
                source=PullRequestWordsSource.REVIEW_BODY,
                author=GitHubAccount(login=review.author.login),
                text=review.body or "",
                written_at=datetime.fromisoformat(review.submitted_at),
            )
            for review in reviews
            if review.submitted_at is not None
        ]

    def _comments(
        self, *, pull_request: PullRequestReference
    ) -> list[PullRequestWords]:
        """
        :param pull_request: The pull request to read.
        :return: Every comment on it, oldest first.
        """
        comments = [
            PostedIssueComment.from_json(data=entry)
            for entry in self.github.get_entries(
                path=pull_request.repository.issue_comments_path(
                    number=pull_request.number
                )
            )
        ]
        return [
            PullRequestWords(
                pull_request=pull_request,
                source=PullRequestWordsSource.PULL_REQUEST_COMMENT,
                author=GitHubAccount(login=comment.author_login),
                text=comment.body,
                written_at=datetime.fromisoformat(comment.created_at),
            )
            for comment in comments
        ]
