"""
The points the owner raised in the review threads of a pull request.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from functools import cache
from re import Pattern

from basstler.github.account import GitHubAccount
from basstler.github.repository import PullRequestReference
from basstler.github.review_models import ReviewThread, ThreadComment
from basstler.regular_expression import Anchor, CharacterRange, CharacterSet
from basstler.regular_expression import RegularExpression
from basstler.review_comments.owner_words import WrittenWords
from basstler.review_comments.records import PullRequestReviewRecord
from basstler.review_criteria.evidence import CommentLink

# %% what the review page words


class ReviewPageOpening(StrEnum):
    """
    How a comment opens whose point the review page worded and the owner sent.
    """

    STATEMENT_QUESTION = "On the statement of step"
    """
    A question the page raised on one statement, answered by the owner.
    """

    PAGE_QUESTION = "On the page of step"
    """
    A question the page raised on a whole step, answered by the owner.
    """

    FINDING = "**Finding"
    """
    A finding of an agent the owner accepted.
    """


# %% one comment


@dataclass(frozen=True)
class SingleCommentWords(WrittenWords):
    """
    The words of one comment of a review thread.
    """

    comment: ThreadComment
    """
    The comment.
    """

    @property
    def text(self) -> str:
        """
        The comment's body.
        """
        return self.comment.body

    @property
    def written_at(self) -> datetime:
        """
        When the comment was posted.
        """
        return datetime.fromisoformat(self.comment.created_at)

    @property
    def names_a_commit(self) -> bool:
        """
        Whether the text holds an abbreviated commit hash, as a session's report of its
        fix does.
        """
        return self.commit_hash_pattern().search(self.text) is not None

    @staticmethod
    @cache
    def commit_hash_pattern() -> Pattern[str]:
        """
        >>> [f[0] for f in SingleCommentWords.commit_hash_pattern().finditer("in 42ecb6c4.")]
        ['42ecb6c4']

        :return: The pattern matching a commit hash of eight characters or more.
        """
        hexadecimal_digit = CharacterSet.any_of(CharacterRange.ASCII_DIGIT, "abcdef")
        return RegularExpression.sequence(
            Anchor.WORD_BOUNDARY,
            hexadecimal_digit.repeated(8, 40),
            Anchor.WORD_BOUNDARY,
        ).compiled()


@dataclass(frozen=True)
class OwnerComment:
    """
    One point the owner raised in a review thread, with what the owner added to it.
    """

    pull_request: PullRequestReference
    """
    The pull request it was raised on.
    """

    link: CommentLink
    """
    Where it can be read.
    """

    path: str
    """
    The file its thread is on.
    """

    quoted_code: str
    """
    The diff hunk its thread is on, whose last line the comment is about.
    """

    text: str
    """
    The owner's words, as written.
    """

    written_at: datetime
    """
    When it was raised.
    """

    follow_ups: tuple[str, ...] = ()
    """
    What the owner wrote later in the same thread, oldest first.
    """

    @property
    def is_prompted(self) -> bool:
        """
        Whether the review page worded the point, which the owner then took on.
        """
        return self.text.startswith(tuple(ReviewPageOpening))

    def last_quoted_lines(self, count: int) -> str:
        """
        :param count: How many lines to show at most.
        :return: The last lines of :attr:`quoted_code`.
        """
        return "\n".join(self.quoted_code.splitlines()[-count:])


# %% the reader


@dataclass(frozen=True)
class OwnerCommentReader:
    """
    Reads the points one owner raised out of saved review threads.
    """

    owner: GitHubAccount
    """
    The account the owner writes under, which the owner's sessions post under as well.
    """

    def comments_of(
        self, record: PullRequestReviewRecord, before: datetime | None = None
    ) -> list[OwnerComment]:
        """
        :param record: A pull request's saved review threads.
        :param before: The time from which on the owner's words are left out.
        :return: The owner's point in each thread holding one, oldest first.
        """
        comments = (
            self._comment_in(record.pull_request, thread, before)
            for thread in record.threads.values()
        )
        return sorted(
            (comment for comment in comments if comment is not None),
            key=lambda comment: comment.written_at,
        )

    def comments_of_every(
        self,
        records: Iterable[PullRequestReviewRecord],
        before: datetime | None = None,
    ) -> list[OwnerComment]:
        """
        :param records: The saved review threads of several pull requests.
        :param before: See :meth:`comments_of`.
        :return: The owner's points in all of them, oldest first.
        """
        return sorted(
            (
                comment
                for record in records
                for comment in self.comments_of(record, before)
            ),
            key=lambda comment: comment.written_at,
        )

    def _comment_in(
        self,
        pull_request: PullRequestReference,
        thread: ReviewThread,
        before: datetime | None,
    ) -> OwnerComment | None:
        """
        :param pull_request: The pull request the thread is on.
        :param thread: A review thread.
        :param before: See :meth:`comments_of`.
        :return: The point the owner raised in it, ``None`` when it holds none.
        """
        own_words = [
            words
            for words in map(SingleCommentWords, thread.comments)
            if self.owner.is_same_account(GitHubAccount(words.comment.author.login))
            and words.says_something
            and not words.is_written_by_session
            and (before is None or words.written_at < before)
        ]
        if not own_words:
            return None
        opening, *replies = own_words
        return OwnerComment(
            pull_request=pull_request,
            link=CommentLink.from_url(opening.comment.page_url),
            path=thread.path,
            quoted_code=opening.comment.quoted_code,
            text=opening.text,
            written_at=opening.written_at,
            follow_ups=tuple(
                reply.text for reply in replies if not reply.names_a_commit
            ),
        )
