"""
The reviews the owner sent on pull requests their lists asked them to review.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

from basstler.git.commit import GitCommit
from basstler.github.account import GitHubAccount
from basstler.github.pull_request_source import PullRequestSource
from basstler.github.repository import PullRequestReference
from basstler.github.rest_models import RestReview
from basstler.github.states import ReviewState
from basstler.plan_site.work_observation.typed_comment import TypedCommentRule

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
class SubmittedReviews:
    """
    Reads the reviews one account sent, without what an assistant posted under it.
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
