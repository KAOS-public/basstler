"""
The day's work once a person's answers about it are taken into account.
"""

from __future__ import annotations

from dataclasses import field
from enum import StrEnum
from typing import Annotated, Self

from pydantic import ConfigDict, Field

from basstler.github.repository import Repository
from basstler.github.wire_form import RepositoryFullName
from basstler.json_model import ValidatedJSONModel
from basstler.recommender.day_list import DayList, EmptyQueue
from basstler.recommender.work_answer import PutOffUntilDay, PutOffUntilOver

# %% what was left out


class PutOffTask(ValidatedJSONModel, config=ConfigDict(use_attribute_docstrings=True)):
    """
    One ranked task the day leaves out, as its owner put it off.
    """

    title: str
    """
    What the work is.
    """

    repository: Annotated[Repository, RepositoryFullName()]
    """
    The repository holding the work.
    """

    answer: Annotated[PutOffUntilDay | PutOffUntilOver, Field(discriminator="kind")]
    """
    The answer that put it off, which names the work and says until when.
    """

    @property
    def notice(self) -> str:
        """
        What a terminal says of it.
        """
        return f"Put off until {self.answer.end}: {self.title} ({self.repository})"


class UnfilledDay(StrEnum):
    """
    Why no other task takes the place of one put off.
    """

    RULES_NOT_PUBLISHED = (
        "No task takes the place of what you put off: an older release made the ranking, "
        "which does not say how to fill the day. Build the site again."
    )
    """
    The ranking comes from a release that did not publish what fills a day.
    """

    POLICY_NOT_PUBLISHED = (
        "No task takes the place of what you put off: the site does not show your "
        "policy's rules, as the repository holding them is not known to be public. The "
        "ranking of the site on your own computer holds them; name it with --ranking."
    )
    """
    The policy's rules are kept back from the site's readers.
    """


# %% the day


class AnsweredDayList(DayList):
    """
    A :class:`DayList` without the work its owner put off.
    """

    put_off: tuple[PutOffTask, ...] = field(kw_only=True)
    """
    Each ranked task left out, the one ranked first leading.
    """

    unfilled_because: str | None = field(kw_only=True)
    """
    Why no other task takes the place of one put off, ``None`` when nothing keeps one
    from it.
    """

    @classmethod
    def from_day_list(
        cls,
        *,
        day_list: DayList,
        put_off: tuple[PutOffTask, ...],
        unfilled_because: str | None,
    ) -> Self:
        """
        :param day_list: The day without the work put off.
        :param put_off: See :attr:`put_off`.
        :param unfilled_because: See :attr:`unfilled_because`.
        :return: The day, saying what it leaves out.
        """
        return cls(**vars(day_list), put_off=put_off, unfilled_because=unfilled_because)

    @property
    def empty_queue(self) -> EmptyQueue:
        """
        :meth:`DayList.empty_queue`, unless what its owner put off emptied it.
        """
        if self.put_off and not self.next_tasks:
            return EmptyQueue.EVERYTHING_PUT_OFF
        return super().empty_queue

    @property
    def closing_lines(self) -> list[str]:
        """
        :meth:`DayList.closing_lines`, after what was put off.
        """
        unfilled = [self.unfilled_because] if self.unfilled_because else []
        return [
            *(task.notice for task in self.put_off),
            *unfilled,
            *super().closing_lines,
        ]
