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
        Whether the time comes from the matter itself rather than from an assumption.
        """
        is_question = self.matter.kind is ItemKind.DECISION
        return is_question or self.matter.changed_lines is not None

    @property
    def time_to_answer(self) -> str:
        """
        How long its answer takes, in words, never less than it does.
        """
        if self.minutes <= MINUTES_IN_AN_HOUR:
            return f"{math.ceil(self.minutes)} min"
        return f"{math.ceil(self.minutes / MINUTES_IN_AN_HOUR)} hours"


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
