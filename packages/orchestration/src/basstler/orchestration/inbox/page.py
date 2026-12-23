"""
The inbox as one page that needs no other file.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.orchestration.inbox.board_rows import ItemKind
from basstler.orchestration.inbox.inbox import Inbox
from basstler.orchestration.inbox.matter import Matter, NextToAct, StandingWork
from basstler.orchestration.locations import OrchestrationLocation
from basstler.render_common import TemplatePage, sanitize_http_url

MINUTES_IN_AN_HOUR = 60
"""
How many minutes an hour has.
"""


@dataclass(frozen=True, kw_only=True)
class InboxCard:
    """
    One matter as the page shows it.
    """

    matter: Matter
    """
    The matter.
    """

    minutes: float
    """
    How long its answer takes the person.
    """

    longest_sitting_minutes: float
    """
    The most minutes the person spends on one matter without a break.
    """

    @property
    def is_review(self) -> bool:
        """
        Whether the matter is a pull request to review.
        """
        return self.matter.kind is ItemKind.REVIEW

    @property
    def is_only_on_a_map(self) -> bool:
        """
        Whether no item asks the person, and only a map gives them the work.
        """
        return self.matter.kind in (None, ItemKind.HOLD)

    @property
    def is_too_long_for_one_sitting(self) -> bool:
        """
        Whether the person should ask for smaller pull requests instead.
        """
        return self.is_review and self.minutes > self.longest_sitting_minutes

    @property
    def is_time_known(self) -> bool:
        """
        Whether the time comes from the matter itself and is not only assumed.
        """
        if self.is_review:
            return self.matter.changed_lines is not None
        return self.matter.kind is ItemKind.DECISION

    @property
    def time_shown(self) -> str:
        """
        What the page says of the time an answer takes.
        """
        if not self.is_time_known:
            return "size not known" if self.is_review else "time not known"
        if self.is_review or self.matter.trial_minutes:
            return self.time_to_answer
        return f"{self.time_to_answer} to read"

    @property
    def time_to_answer(self) -> str:
        """
        How long its answer takes, in words, over an hour rounded up to five minutes.
        """
        if self.minutes <= MINUTES_IN_AN_HOUR:
            return f"{math.ceil(self.minutes)} min"
        minutes = 5 * math.ceil(self.minutes / 5)
        hours, minutes = divmod(minutes, MINUTES_IN_AN_HOUR)
        return f"{hours} h {minutes} min" if minutes else f"{hours} h"


@dataclass(frozen=True, kw_only=True)
class OrderKnowledge:
    """
    How many of some matters each fact their order rests on is known for.
    """

    matters: tuple[Matter, ...]
    """
    The matters.
    """

    @property
    def matter_count(self) -> int:
        """
        How many matters there are.
        """
        return len(self.matters)

    @property
    def ranked_count(self) -> int:
        """
        How many have a place in the order that means something.
        """
        return sum(matter.is_ranked for matter in self.matters)

    @property
    def known_held_count(self) -> int:
        """
        For how many a map says what waits for them.
        """
        return sum(matter.held is not None for matter in self.matters)

    @property
    def known_day_count(self) -> int:
        """
        For how many a board gives the day they were asked.
        """
        return sum(
            matter.asked is not None and matter.asked.is_known
            for matter in self.matters
        )

    @property
    def review_count(self) -> int:
        """
        How many are reviews.
        """
        return sum(matter.kind is ItemKind.REVIEW for matter in self.matters)

    @property
    def sized_review_count(self) -> int:
        """
        How many are reviews of a known size.
        """
        return sum(
            matter.kind is ItemKind.REVIEW and matter.changed_lines is not None
            for matter in self.matters
        )

    @property
    def is_complete(self) -> bool:
        """
        Whether every matter has a place in the order that means something.
        """
        return self.ranked_count == self.matter_count


@dataclass(frozen=True, kw_only=True)
class InboxPage(TemplatePage):
    """
    The page a person answers an inbox from.
    """

    inbox: Inbox
    """
    What the page shows.
    """

    sitting_minutes: tuple[int, ...] = (5, 10, 30, 60)
    """
    The lengths of a sitting the person chooses from.
    """

    first_sitting_minutes: int = 10
    """
    The length chosen when the page opens.
    """

    longest_sitting_minutes: float = 60
    """
    The most minutes the person spends on one matter without a break.
    """

    longest_open_list: int = 8
    """
    The most pieces of stuck work shown with what is known of each in the open.
    """

    @classproperty
    def template(cls) -> str:
        return OrchestrationLocation.INBOX_TEMPLATE.name

    @property
    def cards(self) -> tuple[InboxCard, ...]:
        """
        Every matter that needs the person, in the inbox's order.
        """
        return tuple(
            InboxCard(
                matter=matter,
                minutes=self.inbox.rule.minutes_to_answer(matter=matter),
                longest_sitting_minutes=self.longest_sitting_minutes,
            )
            for matter in self.inbox.matters
        )

    @property
    def knowledge(self) -> OrderKnowledge:
        """
        How much of the order rests on known facts.
        """
        return OrderKnowledge(matters=self.inbox.matters)

    @property
    def standing_groups(self) -> dict[NextToAct, tuple[StandingWork, ...]]:
        """
        What stands still for another reason, by who has to act next.
        """
        groups = {
            next_to_act: tuple(
                work for work in self.inbox.standing if work.next_to_act is next_to_act
            )
            for next_to_act in NextToAct
        }
        return {next_to_act: works for next_to_act, works in groups.items() if works}

    @property
    def html(self) -> str:
        """
        The page's document.
        """
        return self.render_template(
            page=self, inbox=self.inbox, web_address=sanitize_http_url
        )
