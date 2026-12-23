"""
How many pull requests wait for the owner's review, against the owner's own limit.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, kw_only=True)
class ReviewQueue:
    """
    The owner's open pull requests left for review, and how many the owner's priority
    policy allows while new work starts.
    """

    awaiting_review_count: int
    """
    How many wait, drafts left for their author's own review included.
    """

    awaiting_review_limit: int | None
    """
    The most the priority policy allows, ``None`` when the owner keeps none.
    """

    @property
    def is_over_limit(self) -> bool:
        """
        Whether the owner's policy says to start nothing new now.
        """
        return (
            self.awaiting_review_limit is not None
            and self.awaiting_review_count > self.awaiting_review_limit
        )

    @property
    def explanation(self) -> str:
        """
        Why nothing new starts now, empty while the policy does not say so.
        """
        if not self.is_over_limit:
            return ""
        return (
            f"Your own limit is why nothing new starts: {self.awaiting_review_count} "
            f"pull requests wait for your review, and your priority policy allows "
            f"{self.awaiting_review_limit} while new work starts. Review first."
        )
