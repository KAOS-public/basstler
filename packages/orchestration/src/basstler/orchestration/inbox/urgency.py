"""
The order matters are put to the person in.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from basstler.orchestration.inbox.board_rows import ItemKind
from basstler.orchestration.inbox.matter import Matter


@dataclass(frozen=True, kw_only=True)
class UrgencyRule:
    """
    The work a matter holds up, times its wait, over the minutes its answer takes.

    Answering in this order gives the least waiting in all (Smith's rule); the wait
    keeps a small old matter from being passed over for ever.
    """

    changed_lines_per_minute: float = 25
    """
    How many changed lines the person reviews in a minute: an assumption.
    """

    words_per_minute: float = 200
    """
    How many words of a question the person reads in a minute.
    """

    assumed_review_minutes: float = 15
    """
    How long a review takes whose length no board gives.
    """

    days_doubling_urgency: float = 7
    """
    After how many days of waiting a matter counts twice.
    """

    def minutes_to_answer(self, *, matter: Matter) -> float:
        """
        :param matter: A matter.
        :return: The minutes the person needs for it, at least one.
        """
        if matter.kind is not ItemKind.DECISION:
            if matter.changed_lines is None:
                return self.assumed_review_minutes
            return max(1, matter.changed_lines / self.changed_lines_per_minute)
        texts = (matter.title, matter.note, *(option.text for option in matter.options))
        words = sum(len(text.split()) for text in texts)
        return max(1, words / self.words_per_minute) + matter.trial_minutes

    def urgency(self, *, matter: Matter, today: date) -> float:
        """
        :param matter: A matter; one whose wait or work held is not known counts as new,
            or as holding up only itself.
        :param today: The day the order is made on.
        :return: How urgent it is.
        """
        days = 0 if matter.asked is None else matter.asked.days_until(today=today)
        wait = 1 + days / self.days_doubling_urgency
        return matter.held_count * wait / self.minutes_to_answer(matter=matter)

    def ordered(self, *, matters: Iterable[Matter], today: date) -> tuple[Matter, ...]:
        """
        :param matters: The matters to order.
        :param today: The day the order is made on.
        :return: The matters, the most urgent first, equal ones as given.
        """
        return tuple(
            sorted(
                matters, key=lambda matter: -self.urgency(matter=matter, today=today)
            )
        )
