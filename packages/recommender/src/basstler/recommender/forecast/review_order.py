"""
Which open pull request to review next, by how much waiting it removes per line read.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy

from basstler.recommender.forecast.known_work import WorkStep
from basstler.recommender.forecast.played_future import PlayedFuture

PLAYED_DAY_COUNT = 28
"""
How many coming days are played to see what merging a pull request moves earlier.
"""

# %% one pull request's worth


@dataclass(frozen=True, kw_only=True)
class ReviewGain:
    """
    What merging one pull request next does for the work waiting on it.
    """

    step: WorkStep
    """
    The pull request's step.
    """

    waiting_steps: tuple[WorkStep, ...]
    """
    The steps waiting on it, directly or through others.
    """

    days_saved: float
    """
    By how many days those steps land earlier, added up, on average over the runs.
    """

    @property
    def changed_line_count(self) -> int:
        """
        How many lines have to be read, at least one.
        """
        return max(self.step.pull_request.changed_line_count, 1)

    @property
    def days_saved_per_line(self) -> float:
        """
        The waiting removed for each line read.
        """
        return self.days_saved / self.changed_line_count


# %% the order


@dataclass(kw_only=True)
class ReviewOrder:
    """
    Picks open pull requests one after the other, each as if those before it had merged.

    Reviewing one is taken to slow down no other.
    """

    future: PlayedFuture
    """
    The rest of the work, played through.
    """

    merged: frozenset[int] = frozenset()
    """
    The positions of the steps picked so far.
    """

    gains: dict[int, ReviewGain] = field(default_factory=dict)
    """
    What each step that can be read now is worth, by its position, while no step picked
    since has changed it.
    """

    def pick(self, *, count: int) -> list[ReviewGain]:
        """
        :param count: The most pull requests to pick.
        :return: The pull requests to review next, the best first; one nothing waits on
            comes after those something does, the smallest first.
        """
        picked = []
        while len(picked) < count and (readable := self._readable_positions()):
            for position in readable:
                if position not in self.gains:
                    self.gains[position] = self._gain_of(position=position)
            best = max(
                readable,
                key=lambda position: (
                    self.gains[position].days_saved_per_line,
                    -self.gains[position].changed_line_count,
                ),
            )
            picked.append(self.gains[best])
            self._merge(position=best)
        return picked

    def _readable_positions(self) -> list[int]:
        """
        :return: The open pull requests not picked that wait on nothing unmerged.
        """
        work = self.future.work
        return [
            position
            for position, step in enumerate(work.steps)
            if step.is_opened
            and position not in self.merged
            and self.merged.issuperset(work.waits_on[position])
        ]

    def _gain_of(self, *, position: int) -> ReviewGain:
        """
        :param position: A step that can be read now.
        :return: What it is worth after the steps picked so far.
        """
        work = self.future.work
        before = self.future.landing_days_with(landed=self.merged)
        after = self.future.landing_days_with(landed=self.merged | {position})
        waiting = [
            dependent
            for dependent in work.waited_on_by[position]
            if dependent not in self.merged
        ]
        return ReviewGain(
            step=work.steps[position],
            waiting_steps=tuple(work.steps[dependent] for dependent in waiting),
            days_saved=float(
                sum(
                    numpy.mean(
                        before.get(dependent, self.future.landing_days[dependent])
                        - after[dependent]
                    )
                    for dependent in waiting
                )
            ),
        )

    def _merge(self, *, position: int) -> None:
        """
        Take a step as merged, and forget the worth of every step sharing waiting work
        with it.
        """
        work = self.future.work
        moved = set(work.waited_on_by[position])
        self.merged |= {position}
        for other in list(self.gains):
            if other == position or moved.intersection(work.waited_on_by[other]):
                del self.gains[other]
