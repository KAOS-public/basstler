"""
What the owner said on pull requests, and where others wait for them to say more.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from basstler.git.commit import GitCommit
from basstler.github.account import GitHubAccount
from basstler.github.pull_request_source import PullRequestSource
from basstler.github.repository import PullRequestReference
from basstler.github.rest_models import RestReview, WrittenReviewComment
from basstler.github.states import ReviewState
from basstler.plan_site.work_observation.typed_comment import TypedCommentRule
from basstler.regular_expression import (
    CharacterRange,
    CharacterSet,
    RegularExpression,
)

# %% what was sent on one pull request


@dataclass(frozen=True, kw_only=True)
class ListedReview:
    """
    What the owner sent on one pull request since a list asked them to review it.
    """

    first_listed: date
    """
    The first day a list did.
    """

    reviews: tuple[RestReview, ...]
    """
    Each review they sent since, the oldest first.
    """

    def covers_commit(self, *, commit: GitCommit | None) -> bool:
        """
        :param commit: The newest commit, ``None`` when nothing says.
        :return: Whether they reviewed that one.
        """
        return commit is not None and any(
            review.commit == commit for review in self.reviews
        )

    @property
    def days(self) -> frozenset[date]:
        """
        The day each commit was first reviewed.
        """
        day_by_commit: dict[GitCommit | None, date] = {}
        for review in self.reviews:
            day_by_commit.setdefault(review.commit, review.sent_at.date())
        return frozenset(day_by_commit.values())


# %% reading them


@dataclass(frozen=True, kw_only=True)
class AccountReading:
    """
    Reads what was said on pull requests, telling what one account's owner said from
    what an assistant posted under it.
    """

    source: PullRequestSource
    """
    Reads the pull requests.
    """

    account: GitHubAccount
    """
    The account.
    """

    rule: TypedCommentRule = TypedCommentRule()
    """
    Tells what an assistant posted.
    """


@dataclass(frozen=True, kw_only=True)
class SubmittedReviews(AccountReading):
    """
    Reads the reviews the account's owner sent.
    """

    def read_listed_review(
        self, *, reference: PullRequestReference, first_listed: date
    ) -> ListedReview:
        """
        :param reference: A pull request of a repository that can be read.
        :param first_listed: The first day a list asked for its review.
        :return: What was sent on it from that day on.
        """
        sent = tuple(
            review
            for review in self.source.reviews_of(
                repository=reference.repository, number=reference.number
            )
            if review.state not in (ReviewState.PENDING, ReviewState.DISMISSED)
            and review.sent_at is not None
            and review.sent_at.date() >= first_listed
            and self.account.is_same_account(
                other=GitHubAccount(login=review.author.login)
            )
        )
        own = frozenset(self._own_among(reviews=sent, reference=reference))
        return ListedReview(
            first_listed=first_listed,
            reviews=tuple(review for review in sent if review.identifier in own),
        )

    def _own_among(
        self, *, reviews: tuple[RestReview, ...], reference: PullRequestReference
    ) -> Iterator[int | None]:
        """
        :param reviews: Reviews sent under the account.
        :param reference: Their pull request.
        :return: The identifier of each that is a verdict alone, has words the owner
            typed, or begins a thread they typed; the comments are asked for only when
            nothing else says.
        """
        unclear = False
        for review in reviews:
            text = (review.body or "").strip()
            is_verdict_alone = not text and review.state is not ReviewState.COMMENTED
            if is_verdict_alone or self.rule.is_typed_text(text=text):
                yield review.identifier
            else:
                unclear = True
        if not unclear:
            return
        for comment in self.source.review_comments_of(reference=reference):
            if comment.answered_comment is None and self.rule.is_typed(comment=comment):
                yield comment.review_identifier


class ConversationTurn(StrEnum):
    """
    Whom an open conversation of a review waits for.
    """

    OWNER = "owner"
    COLLEAGUE = "colleague"
    SESSION = "session"
    """
    A session of the owner's that answers what was asked.
    """


MENTION = RegularExpression.sequence(
    "@",
    CharacterSet.any_of(CharacterRange.ASCII_ALPHANUMERIC, "-").repeated(
        minimum=1, maximum=39
    ),
).compiled()
"""
An account named in a comment.
"""


@dataclass(frozen=True, kw_only=True)
class ReviewConversations(AccountReading):
    """
    Tells whom a pull request's open conversations wait for.
    """

    def turn_in(
        self, *, reference: PullRequestReference, openings: Collection[int | None]
    ) -> ConversationTurn | None:
        """
        :param reference: A pull request of a repository that can be read.
        :param openings: The comment that began each of its open conversations.
        :return: Who has to go on with them: a session while any waits for one, then
            the owner, then a colleague; ``None`` without a conversation.
        """
        if not openings:
            return None
        comments = sorted(
            self.source.review_comments_of(reference=reference),
            key=lambda comment: comment.sent_at,
        )
        first_by_opening = {
            comment.identifier: comment
            for comment in comments
            if comment.answered_comment is None
        }
        last_by_opening = first_by_opening | {
            comment.answered_comment: comment
            for comment in comments
            if comment.answered_comment is not None
        }
        turns = {
            (
                self._turn_after(
                    first=first_by_opening[opening], last=last_by_opening[opening]
                )
                if opening in first_by_opening
                else ConversationTurn.SESSION
            )
            for opening in openings
        }
        return next(
            turn
            for turn in (
                ConversationTurn.SESSION,
                ConversationTurn.OWNER,
                ConversationTurn.COLLEAGUE,
            )
            if turn in turns
        )

    def _turn_after(
        self, *, first: WrittenReviewComment, last: WrittenReviewComment
    ) -> ConversationTurn:
        """
        :param first: The comment that began a conversation.
        :param last: Its last one, *first* while nobody answered.
        :return: Whom it waits for.
        """
        is_from_owner = self._is_under_account(comment=last) and self.rule.is_typed(
            comment=last
        )
        if not is_from_owner and self._names_owner(comment=last):
            return ConversationTurn.OWNER
        if self._is_under_account(comment=first):
            is_answered = last is not first and not is_from_owner
            return ConversationTurn.OWNER if is_answered else ConversationTurn.SESSION
        if self._is_under_account(comment=last):
            return ConversationTurn.COLLEAGUE
        return ConversationTurn.SESSION

    def _is_under_account(self, *, comment: WrittenReviewComment) -> bool:
        """
        :param comment: A comment.
        :return: Whether the owner or an assistant posted it under the account.
        """
        return comment.author is not None and self.account.is_same_account(
            other=comment.author
        )

    def _names_owner(self, *, comment: WrittenReviewComment) -> bool:
        """
        :param comment: A comment.
        :return: Whether it calls the account's owner by name.
        """
        return f"@{self.account.login}".casefold() in MENTION.findall(
            comment.body.casefold()
        )
