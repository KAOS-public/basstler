"""
What the owner said on pull requests, and where others wait for them to say more.
"""

from __future__ import annotations

from collections import defaultdict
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
from basstler.markdown_code_block import CodeFenceMark
from basstler.plan_site.work_observation.typed_comment import TypedCommentRule
from basstler.regular_expression import (
    Anchor,
    BacktickQuoted,
    CharacterClass,
    CharacterRange,
    CharacterSet,
    RegularExpression,
    Separator,
    Wildcard,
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


PARAGRAPH_END = RegularExpression.sequence(
    Separator.LINE_BREAK, Separator.WHITESPACE.zero_or_more(), Separator.LINE_BREAK
)
"""
The blank line after a paragraph.
"""

NOT_SAID = RegularExpression.either(
    RegularExpression.sequence(
        CodeFenceMark.BACKTICKS,
        Wildcard.ANY_CHARACTER.zero_or_more(shortest=True),
        CodeFenceMark.BACKTICKS,
    ),
    BacktickQuoted(
        RegularExpression.sequence(
            RegularExpression.negative_lookahead(piece=PARAGRAPH_END),
            CharacterSet.any_except("`"),
        ).one_or_more()
    ),
    RegularExpression.sequence(
        Anchor.LINE_START,
        Separator.SPACE.zero_or_more(),
        ">",
        Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK.zero_or_more(),
    ),
).compiled()
"""
The code and the quotes of a comment, which its author does not say to anybody.
"""

MENTION = RegularExpression.sequence(
    RegularExpression.negative_lookbehind(piece=CharacterClass.WORD_CHARACTER),
    "@",
    CharacterSet.any_of(CharacterRange.ASCII_ALPHANUMERIC, "-").repeated(
        minimum=1, maximum=39
    ),
).compiled()
"""
An account named in a comment, which the end of a mail address is not.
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
            the owner, then a colleague; ``None`` while none waits for anybody.
        """
        if not openings:
            return None
        comments_by_opening: defaultdict[int | None, list[WrittenReviewComment]] = (
            defaultdict(list)
        )
        for comment in sorted(
            self.source.review_comments_of(reference=reference),
            key=lambda comment: comment.sent_at,
        ):
            opening = comment.answered_comment or comment.identifier
            comments_by_opening[opening].append(comment)
        turns = {
            self._turn_after(comments=comments_by_opening[opening])
            if opening in comments_by_opening
            else ConversationTurn.SESSION
            for opening in openings
        }
        return next(
            (
                turn
                for turn in (
                    ConversationTurn.SESSION,
                    ConversationTurn.OWNER,
                    ConversationTurn.COLLEAGUE,
                )
                if turn in turns
            ),
            None,
        )

    def _turn_after(
        self, *, comments: list[WrittenReviewComment]
    ) -> ConversationTurn | None:
        """
        :param comments: A conversation's comments, the oldest first.
        :return: Whom it waits for, ``None`` for nobody: an app began it and the owner
            did not go on with it. What an app says changes nothing.
        """
        first = comments[0]
        from_people = [
            comment
            for comment in comments
            if comment.author is None or not comment.author.is_app
        ]
        if not from_people:
            return None
        last = from_people[-1]
        is_from_owner = self._is_under_account(comment=last) and self.rule.is_typed(
            comment=last
        )
        if self._asks_owner(comments=from_people):
            return ConversationTurn.OWNER
        if first.author is not None and first.author.is_app:
            return ConversationTurn.SESSION if is_from_owner else None
        if self._is_under_account(comment=first):
            is_answered = last is not first and not is_from_owner
            return ConversationTurn.OWNER if is_answered else ConversationTurn.SESSION
        if self._is_under_account(comment=last):
            return ConversationTurn.COLLEAGUE
        return ConversationTurn.SESSION

    def _asks_owner(self, *, comments: list[WrittenReviewComment]) -> bool:
        """
        :param comments: A conversation's comments, the oldest first.
        :return: Whether one calls the owner by name that nothing under their account
            answered.
        """
        for comment in reversed(comments):
            is_under_account = self._is_under_account(comment=comment)
            if is_under_account and self.rule.is_typed(comment=comment):
                return False
            if self._names_owner(comment=comment):
                return True
            if is_under_account:
                return False
        return False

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
        said = NOT_SAID.sub(Separator.SPACE, comment.body.casefold())
        return f"@{self.account.login}".casefold() in MENTION.findall(said)
