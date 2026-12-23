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
    def is_too_long_for_one_sitting(self) -> bool:
        """
        Whether the person should ask for smaller pull requests instead.
        """
        return self.is_review and self.minutes > self.longest_sitting_minutes

    @property
    def is_time_known(self) -> bool:
        """
        Whether a board says enough to tell how long its answer takes.
        """
        is_length_known = not self.is_review or self.matter.changed_lines is not None
        return self.matter.is_ranked and is_length_known

    @property
    def time_shown(self) -> str:
        """
        What the page says of the time an answer takes.
        """
        if not self.matter.is_ranked:
            return "not ranked"
        return self.time_to_answer if self.is_time_known else "length not known"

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
    def ranked_count(self) -> int:
        """
        How many matters have a place in the order that means something.
        """
        return sum(matter.is_ranked for matter in self.inbox.matters)

    @property
    def unknown_count(self) -> int:
        """
        How many rows, or boards without any, may ask something the page does not show.
        """
        return sum(problem.may_hide_a_matter for problem in self.inbox.problems)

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
