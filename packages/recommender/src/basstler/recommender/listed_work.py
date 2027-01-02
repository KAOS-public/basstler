"""
What a ranking knows of a piece of work: whether it is there, and whether it is over.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Self

from basstler.plan.dependencies import ItemReference
from basstler.recommender.day_refill import DayRefill
from basstler.recommender.ranking_origin import RankingOrigin
from basstler.recommender.work_name import WorkName, WorkReference

# %% the listing


@dataclass(frozen=True, kw_only=True)
class ListedWork:
    """
    The work of a ranking's repositories that is not finished.
    """

    unfinished: frozenset[WorkReference] | None
    """
    Every plan item not done and every open issue, ``None`` when the ranking does not
    say.
    """

    origin: RankingOrigin
    """
    What was read to find them, and what could not be.
    """

    @classmethod
    def from_ranking(cls, *, refill: DayRefill | None, origin: RankingOrigin) -> Self:
        """
        :param refill: What a ranking's day is filled again from, ``None`` in the
            ranking of a release that did not publish it.
        :param origin: What the ranking was made from.
        :return: The work the ranking knows.
        """
        work_name = WorkName()
        return cls(
            unfinished=None
            if refill is None
            else frozenset(
                work_name.read(value=name) for name in refill.unfinished_work
            ),
            origin=origin,
        )

    def is_over(self, *, work: WorkReference) -> bool:
        """
        :param work: Some work.
        :return: Whether it is finished or gone; not while that is unknown, since what
            holds it was not read.
        """
        return (
            self.unfinished is not None
            and work not in self.unfinished
            and self.was_read(work=work)
        )

    def was_read(self, *, work: WorkReference) -> bool:
        """
        :param work: Some work.
        :return: Whether the plan or the issues it is among were read whole.
        """
        if isinstance(work, ItemReference):
            repository, plan_id = work.notes_repository, work.plan_id
        else:
            repository, plan_id = work.repository, None
        return repository in self.origin.ranked_repositories and not any(
            unread.repository == repository and unread.plan_id == plan_id
            for unread in self.origin.unread
        )
