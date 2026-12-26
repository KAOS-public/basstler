"""
How a piece of work stands, in the few words of one chip.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import PurePosixPath
from urllib.parse import urlsplit

from basstler.json_model import ValidatedJSONModel
from basstler.plan_site.chip_tone import ChipTone
from basstler.plan_site.daily_list import ListedGoal
from basstler.plan_site.private_day.task_actions import TaskAtHand
from basstler.recommender.page_documents import LinkKind, PageLink
from basstler.recommender.seen_pull_request import CHECK_WORDS, SeenPullRequest
from basstler.recommender.wording import CountedNoun, PlainDay, SentenceStart

# %% the chip


class StateChip(ValidatedJSONModel):
    """
    How one piece of work stands.
    """

    text: str
    """
    What the chip reads.
    """

    tone: ChipTone
    """
    How it is coloured.
    """

    url: str | None = None
    """
    The page it opens, ``None`` without one.
    """

    explanation: str = ""
    """
    The same in more words, empty when there are none.
    """


# %% choosing what it says


@dataclass(frozen=True, kw_only=True)
class TaskState:
    """
    What is known of how one task stands.
    """

    at_hand: TaskAtHand
    """
    The task.
    """

    day: date
    """
    The day it is seen on.
    """

    seen_by_url: Mapping[str, SeenPullRequest] = field(default_factory=dict)
    """
    Each pull request that was read, under its address in lower case.
    """

    goal: ListedGoal | None = None
    """
    How what it is a step of stands, ``None`` when nothing aims at it.
    """

    @property
    def chip(self) -> StateChip:
        """
        The first that is known: its pull request, its plan or its issue, the day its
        goal is due, its page.
        """
        return next(self._chips())

    def _chips(self) -> Iterator[StateChip]:
        """
        :return: Every chip there is for it, the one that says most first.
        """
        if self.at_hand.task.open_pull_request is not None:
            yield self._chip_of_seen(pull_request=self.at_hand.task.open_pull_request)
        for link in self.at_hand.links:
            if link.kind is LinkKind.PULL_REQUEST:
                yield from self._chips_of_pull_request(link=link)
        for link in self.at_hand.links:
            if link.kind is LinkKind.PLAN_ITEM:
                yield self._chip_in_plan(link=link)
            elif link.kind is LinkKind.ISSUE:
                yield self._chip_on(
                    link=link,
                    text=f"Issue #{self._number_in(link=link)}",
                    tone=ChipTone.ACTIVE,
                )
        if self.goal is not None:
            yield self._chip_of_goal(goal=self.goal)
        for link in self.at_hand.links:
            if link.kind in (LinkKind.PAGE, LinkKind.PAPER):
                yield self._chip_on(link=link, text=link.kind.capitalize())
        yield StateChip(text="In no plan", tone=ChipTone.IDLE)

    # %% one chip

    def _chips_of_pull_request(self, *, link: PageLink) -> Iterator[StateChip]:
        """
        :param link: A link to a pull request.
        :return: What holds it, its number alone where it was not read, and nothing once
            it is merged or closed: that says nothing of what is left to do.
        """
        seen = self.seen_by_url.get(link.url.lower())
        if seen is None:
            yield self._chip_on(link=link, text=f"#{self._number_in(link=link)}")
        elif seen.is_open:
            yield self._chip_of_seen(pull_request=seen)

    @staticmethod
    def _number_in(*, link: PageLink) -> str:
        """
        :param link: A link to an issue or a pull request.
        :return: Its number.
        """
        return PurePosixPath(urlsplit(link.url).path).name

    @staticmethod
    def _chip_on(
        *, link: PageLink, text: str, tone: ChipTone = ChipTone.IDLE
    ) -> StateChip:
        """
        :param link: What the chip opens.
        :param text: What it reads.
        :param tone: How it is coloured.
        :return: The chip.
        """
        return StateChip(
            text=text, tone=tone, url=link.url, explanation=link.state or link.title
        )

    def _chip_of_seen(self, *, pull_request: SeenPullRequest) -> StateChip:
        """
        :param pull_request: An open pull request that was read.
        :return: What holds it, its checks when nothing does.
        """
        text = CHECK_WORDS[pull_request.checks]
        tone = (
            ChipTone.IDLE
            if pull_request.checks is None
            else ChipTone.from_check_state(check_state=pull_request.checks)
        )
        if pull_request.open_thread_count:
            text = CountedNoun(
                count=pull_request.open_thread_count, singular="open thread"
            ).text
            tone = ChipTone.WARNING
        elif pull_request.conflicts_with_base and tone is not ChipTone.BAD:
            text = "conflicts"
            tone = ChipTone.WARNING
        return StateChip(
            text=f"#{pull_request.number}: {text}",
            tone=tone,
            url=pull_request.reference.url,
            explanation=pull_request.state_text_on(day=self.day),
        )

    def _chip_in_plan(self, *, link: PageLink) -> StateChip:
        """
        :param link: The work's place on the plan site.
        :return: How far its plan says it is.
        """
        if link.state is None:
            return self._chip_on(link=link, text="In a plan")
        observed = self.at_hand.task.observed
        is_begun = observed is not None and observed.is_started
        return self._chip_on(
            link=link,
            text=SentenceStart(words=link.state).text,
            tone=ChipTone.ACTIVE if is_begun else ChipTone.IDLE,
        )

    def _chip_of_goal(self, *, goal: ListedGoal) -> StateChip:
        """
        :param goal: How what the task is a step of stands.
        :return: The day that is due.
        """
        due_day = PlainDay(named_day=goal.deadline, day=self.day).text
        return StateChip(
            text=SentenceStart(words=f"{goal.result or ''} due {due_day}".strip()).text,
            tone=ChipTone.WARNING,
            explanation=goal.title,
        )
