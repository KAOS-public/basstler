"""
Reading the words the owner wrote on a pull request beyond its review threads, apart from
the words of the sessions that post under the owner's login.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from basstler.github.client import GitHubReader
from basstler.github.constants import ClaudeCodeSessionLink
from basstler.github.issue import PostedIssueComment
from basstler.github.post import GitHubPost
from basstler.github.repository import PullRequestReference
from basstler.upstream_reviews.readers import PullRequestSource

# %% what a session's words carry


class SessionLink(StrEnum):
    """
    The links into Claude Code that every footer a session ends its words with holds.
    """

    CODE = "https://claude.ai/code"
    COMMAND_LINE = "https://claude.com/claude-code"
    SESSION = ClaudeCodeSessionLink.URL_PREFIX


# %% the words


class OwnerWordSource(StrEnum):
    """
    Where on a pull request the owner wrote some words.
    """

    REVIEW_BODY = "review body"
    PULL_REQUEST_COMMENT = "pull request comment"


@dataclass(frozen=True)
class OwnerWord:
    """
    Something the owner wrote on a pull request.
    """

    pull_request: PullRequestReference
    """
    The pull request it was written on.
    """

    source: OwnerWordSource
    """
    Where on the pull request it was written.
    """

    text: str
    """
    The words, as written.
    """

    written_at: str
    """
    When they were written, as an ISO 8601 timestamp.
    """


# %% the reader


@dataclass(frozen=True)
class OwnerWordsReader:
    """
    Reads what the owner wrote on a pull request in its review bodies and comments.
    """

    owner_login: str
    """
    The login the owner writes under, which the owner's sessions post under as well.
    """

    pull_request_source: PullRequestSource
    """
    Reads the pull request's reviews.
    """

    github: GitHubReader
    """
    Lists the pull request's comments.
    """

    def read(self, pull_request: PullRequestReference) -> list[OwnerWord]:
        """
        :param pull_request: The pull request to read.
        :return: The owner's words on it, review bodies first and then comments, each
            oldest first; what holds a link into Claude Code or opens with a post
            marker is a session's.
        """
        reviews = self.pull_request_source.read_current_state(
            pull_request.number
        ).reviews
        comments = [
            PostedIssueComment.from_json(entry)
            for entry in self.github.get_entries(
                pull_request.repository.issue_comments_path(pull_request.number)
            )
        ]
        return [
            OwnerWord(
                pull_request,
                OwnerWordSource.REVIEW_BODY,
                review.body,
                review.submitted_at,
            )
            for review in reviews
            if self._is_owner(review.author.login) and self._is_owner_text(review.body)
        ] + [
            OwnerWord(
                pull_request,
                OwnerWordSource.PULL_REQUEST_COMMENT,
                comment.body,
                comment.created_at,
            )
            for comment in comments
            if self._is_owner(comment.author_login)
            and self._is_owner_text(comment.body)
        ]

    def _is_owner(self, login: str) -> bool:
        """
        :param login: Whoever wrote some words.
        :return: Whether it is the owner's login, which GitHub reads in any letter case.
        """
        return login.casefold() == self.owner_login.casefold()

    @staticmethod
    def _is_owner_text(text: str) -> bool:
        """
        :param text: A review body or comment posted under the owner's login.
        :return: Whether it says something and no session wrote it.
        """
        return (
            bool(text.strip())
            and not any(link in text for link in SessionLink)
            and not GitHubPost.is_marked(text)
        )
