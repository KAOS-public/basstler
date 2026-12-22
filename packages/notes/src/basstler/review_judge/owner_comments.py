"""
The points the owner raised in the review of a pull request: in its threads, in the
bodies of the reviews and in the comments below it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from functools import cache
from re import Pattern
from typing import Annotated

from pydantic import Field

from basstler.github.account import GitHubAccount
from basstler.github.repository import PullRequestReference
from basstler.github.wire_form import PullRequestNumber
from basstler.json_model import ValidatedJSONModel
from basstler.regular_expression import Anchor, CharacterRange, CharacterSet
from basstler.regular_expression import RegularExpression
from basstler.review_comments.owner_words import WrittenWords
from basstler.review_criteria.evidence import CommentLink, CommentUrl
from basstler.review_judge.review_posts import (
    PostedThreadComment,
    PostedWords,
    PullRequestPosts,
)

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
class SinglePostWords(WrittenWords):
    """
    The words of one post on a pull request.
    """

    post: PostedWords
    """
    The post.
    """

    @property
    def text(self) -> str:
        """
        The post's body.
        """
        return self.post.body

    @property
    def written_at(self) -> datetime:
        """
        When it was posted.
        """
        return self.post.written_at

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
        >>> [f[0] for f in SinglePostWords.commit_hash_pattern().finditer("in 42ecb6c4.")]
        ['42ecb6c4']

        :return: The pattern matching a commit hash of eight characters or more.
        """
        hexadecimal_digit = CharacterSet.any_of(CharacterRange.ASCII_DIGIT, "abcdef")
        return RegularExpression.sequence(
            Anchor.WORD_BOUNDARY,
            hexadecimal_digit.repeated(8, 40),
            Anchor.WORD_BOUNDARY,
        ).compiled()


class OwnerComment(ValidatedJSONModel):
    """
    One point the owner raised in a review, with what the owner added to it.
    """

    pull_request: Annotated[
        PullRequestReference, Field(alias="number"), PullRequestNumber()
    ]
    """
    The pull request it was raised on.
    """

    link: Annotated[CommentLink, CommentUrl()]
    """
    Where it can be read.
    """

    path: str
    """
    The file its thread is on, empty for a point on the whole change.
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

    commit_hash: str | None = None
    """
    The commit the owner was looking at, ``None`` where GitHub does not say.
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


# %% one review


class ChangeSize(StrEnum):
    """
    How big a pull request is.
    """

    BIG = "over 400 lines"
    """
    One that is hard to read in one sitting.
    """

    SMALL = "up to 400 lines"
    """
    Any other.
    """

    @classmethod
    def from_line_count(
        cls, changed_line_count: int, small_line_limit: int = 400
    ) -> ChangeSize:
        """
        :param changed_line_count: How many lines a change adds and removes.
        :param small_line_limit: The most lines a small change has.
        :return: Its size.
        """
        return cls.BIG if changed_line_count > small_line_limit else cls.SMALL


class OwnerReview(ValidatedJSONModel):
    """
    Everything the owner wrote on one pull request.
    """

    pull_request: Annotated[
        PullRequestReference, Field(alias="number"), PullRequestNumber()
    ]
    """
    The pull request.
    """

    is_own_work: bool
    """
    Whether the owner opened it.
    """

    changed_line_count: int
    """
    How many lines it adds and removes.
    """

    comments: Annotated[tuple[OwnerComment, ...], Field(min_length=1)]
    """
    The points raised, oldest first.
    """

    @property
    def size(self) -> ChangeSize:
        """
        How big the pull request is.
        """
        return ChangeSize.from_line_count(self.changed_line_count)

    @property
    def first_reviewed_commit(self) -> str | None:
        """
        The hash of the commit the first point naming one was raised at.
        """
        return next(
            (comment.commit_hash for comment in self.comments if comment.commit_hash),
            None,
        )

    @property
    def comments_at_first_commit(self) -> tuple[OwnerComment, ...]:
        """
        What the owner wrote looking at :attr:`first_reviewed_commit`; a point naming no
        commit counts when a later one still names that commit.
        """
        at_first = [
            comment.written_at
            for comment in self.comments
            if comment.commit_hash == self.first_reviewed_commit
        ]
        return tuple(
            comment
            for comment in self.comments
            if comment.commit_hash == self.first_reviewed_commit
            or (comment.commit_hash is None and comment.written_at <= max(at_first))
        )


# %% the reader


@dataclass(frozen=True)
class OwnerCommentReader:
    """
    Reads the points one owner raised out of what was posted on a pull request.
    """

    owner: GitHubAccount
    """
    The account the owner writes under, which the owner's sessions post under as well.
    """

    def review_in(self, posts: PullRequestPosts) -> OwnerReview | None:
        """
        :param posts: What was posted on a pull request.
        :return: The owner's review of it, ``None`` when the owner raised no point.
        """
        comments = self.comments_of(posts)
        if not comments:
            return None
        return OwnerReview(
            pull_request=posts.pull_request,
            is_own_work=self._opened(posts),
            changed_line_count=posts.change.changed_line_count,
            comments=tuple(comments),
        )

    def comments_of(self, posts: PullRequestPosts) -> list[OwnerComment]:
        """
        :param posts: What was posted on a pull request.
        :return: The owner's point in each thread holding one, and each of the owner's
            posts on the whole change, oldest first.
        """
        comments = [
            *(self._point_in(posts, thread) for thread in posts.threads),
            *(self._point_in(posts, (post,)) for post in posts.on_whole_change),
        ]
        return sorted(
            (comment for comment in comments if comment is not None),
            key=lambda comment: comment.written_at,
        )

    def _opened(self, posts: PullRequestPosts) -> bool:
        """
        :param posts: What was posted on a pull request.
        :return: Whether the owner opened that pull request.
        """
        return self._is_owner(posts.change.author.login)

    def _is_owner(self, login: str) -> bool:
        """
        :param login: A GitHub login.
        :return: Whether it is the owner's.
        """
        return self.owner.is_same_account(GitHubAccount(login))

    def _point_in(
        self, posts: PullRequestPosts, thread: tuple[PostedWords, ...]
    ) -> OwnerComment | None:
        """
        :param posts: What was posted on the pull request.
        :param thread: Posts answering one another, oldest first.
        :return: The point the owner raised in them, ``None`` when they hold none: on
            the owner's own work, words in another person's thread only answer it.
        """
        if self._opened(posts) and not self._is_owner(thread[0].author.login):
            return None
        own_words = [
            words
            for words in map(SinglePostWords, thread)
            if self._is_owner(words.post.author.login)
            and words.says_something
            and not words.is_written_by_session
        ]
        if not own_words:
            return None
        opening, *replies = own_words
        place = opening.post
        is_on_line = isinstance(place, PostedThreadComment)
        return OwnerComment(
            pull_request=posts.pull_request,
            link=CommentLink.from_url(place.web_url),
            path=place.path if is_on_line else "",
            quoted_code=place.quoted_code if is_on_line else "",
            text=opening.text,
            written_at=opening.written_at,
            commit_hash=place.commit_hash,
            follow_ups=tuple(
                reply.text for reply in replies if not reply.names_a_commit
            ),
        )
