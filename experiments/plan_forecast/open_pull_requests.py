"""
Computes from the kept data how open pull requests stopped merging, and what counting
stacks changes in the recommender's order on the day the data was read.

Run with
``python experiments/plan_forecast/open_pull_requests.py``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta

from cases import LAST_KNOWN_DAY
from judge import share_text
from measure import WhatHappened
from recommender_order import RecommenderOrder

from basstler.recommender.forecast.pace import ONE_DAY, WorkHistory
from basstler.recommender.forecast.pull_request_history import PullRequestLifetime
from basstler.standard_streams import StandardStreamHandler

logger = logging.getLogger(__name__)
"""
What the numbers are printed through.
"""

ONE_WEEK = timedelta(days=7)
"""
How long a pull request has to be open to count as one left lying.
"""

# %% how open pull requests stopped merging


@dataclass(frozen=True, kw_only=True)
class OpenStock:
    """
    How many pull requests were open, and how soon they merged.
    """

    history: WorkHistory
    """
    The pull requests.
    """

    first_day: date = date(2026, 11, 8)
    """
    The day from which on pull requests are followed.
    """

    @property
    def followed(self) -> list[PullRequestLifetime]:
        """
        The pull requests opened from :attr:`first_day` on.
        """
        return [
            known
            for known in self.history.pull_requests.pull_requests
            if known.opened_on >= self.first_day
        ]

    @staticmethod
    def _merged_within(*, known: PullRequestLifetime, age: timedelta) -> bool:
        """
        :param known: A pull request.
        :param age: How long after it was opened.
        :return: Whether it had merged by then.
        """
        return known.merged_at is not None and known.merged_at <= known.created_at + age

    def report(self) -> None:
        """
        Print every number.
        """
        for day in (date(2026, 11, 5), date(2026, 11, 25), LAST_KNOWN_DAY):
            logger.info(
                "open at the first moment of %s: %d",
                day,
                len(
                    [
                        *self.history.pull_requests.as_known_on(
                            day=day
                        ).open_pull_requests
                    ]
                ),
            )
        last_moment = datetime.combine(LAST_KNOWN_DAY, time(), tzinfo=UTC)
        logger.info(
            "opened since %s, merged within a day: %s",
            self.first_day,
            share_text(
                [
                    self._merged_within(known=known, age=ONE_DAY)
                    for known in self.followed
                    if known.created_at + ONE_DAY <= last_moment
                ]
            ),
        )
        logger.info(
            "of those still open after a week, merged within the next: %s",
            share_text(
                [
                    self._merged_within(known=known, age=2 * ONE_WEEK)
                    for known in self.followed
                    if known.created_at + 2 * ONE_WEEK <= last_moment
                    and (
                        known.closed_at is None
                        or known.closed_at > known.created_at + ONE_WEEK
                    )
                ]
            ),
        )


# %% what counting stacks changes


@dataclass(frozen=True, kw_only=True)
class StackEffect:
    """
    The recommender's order without and with stacks counted, on one day.
    """

    without_stacks: RecommenderOrder
    """
    The order as it is.
    """

    with_stacks: RecommenderOrder
    """
    The order with stacked pull requests counted as waiting.
    """

    @classmethod
    def when_read(cls, *, history: WorkHistory) -> StackEffect:
        """
        :param history: The plans and pull requests.
        :return: The effect on the day the data was read, everything read known.
        """
        day = LAST_KNOWN_DAY + ONE_DAY
        known = replace(
            history, plan_history=replace(history.plan_history, last_day=day)
        )
        return cls(
            without_stacks=RecommenderOrder(
                history=known, day=day, counts_stacks=False
            ),
            with_stacks=RecommenderOrder(history=known, day=day, counts_stacks=True),
        )

    def report(self, *, shown_count: int = 10) -> None:
        """
        Print what moves.

        :param shown_count: How many of the first pull requests are printed.
        """
        before = self.without_stacks.ranked_numbers
        after = self.with_stacks.ranked_numbers
        open_numbers = {
            known.number
            for known in self.without_stacks.pull_requests.open_pull_requests
        }
        heads = self.without_stacks.pull_requests.by_head_branch_name
        stacked = {
            number
            for number in open_numbers
            if (
                base := heads.get(
                    self.without_stacks.pull_requests.by_number[number].base_branch_name
                )
            )
            is not None
            and base.is_open
        }
        logger.info(
            "open: %d; listed by the recommender: %d; stacked on another open one: %d, "
            "of which no plan item names %d",
            len(open_numbers),
            len(before),
            len(stacked),
            len(stacked - set(before)),
        )
        moves = {
            number: before.index(number) - after.index(number)
            for number in before
            if before.index(number) != after.index(number)
        }
        logger.info(
            "that stand elsewhere once stacks count: %d; the most places up %d, down %d",
            len(moves),
            max(moves.values(), default=0),
            -min(moves.values(), default=0),
        )
        logger.info("first %d as it is: %s", shown_count, before[:shown_count])
        logger.info("first %d with stacks: %s", shown_count, after[:shown_count])
        waiting_before, waiting_after = (
            order.waiting_counts for order in (self.without_stacks, self.with_stacks)
        )
        for number in after:
            if waiting_before[number] != waiting_after[number]:
                logger.info(
                    "#%d: %d waiting, %d with stacks; place %d, then %d",
                    number,
                    waiting_before[number],
                    waiting_after[number],
                    before.index(number) + 1,
                    after.index(number) + 1,
                )


if __name__ == "__main__":
    logger.addHandler(StandardStreamHandler())
    logger.setLevel(logging.INFO)
    read_history = WhatHappened.read().history
    OpenStock(history=read_history).report()
    StackEffect.when_read(history=read_history).report()
