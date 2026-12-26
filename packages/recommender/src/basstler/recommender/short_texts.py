"""
The few words the owner's page shows of a piece of work before they open it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import cached_property
from pathlib import Path
from typing import Annotated, Self

from pydantic import AfterValidator, ConfigDict

from basstler.recommender.assessed_task import AssessedTask
from basstler.recommender.exceptions import ShortTextOverLimit
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import NamedPolicyEntry
from basstler.recommender.private_inputs import (
    CalendarDayText,
    HasWorkReference,
    PrivateInputs,
)

# %% how much a reader takes in


@dataclass(frozen=True, kw_only=True)
class FoldedTaskLimits:
    """
    How many words a task shows before it is opened.
    """

    most_words: int = 25
    """
    The most in all, its title and buttons included.
    """

    most_reason_words: int = 8
    """
    The most its reason has.
    """

    words_beside_texts: int = 8
    """
    How many its kind, its size, its state and its buttons usually take.
    """

    @property
    def most_written_words(self) -> int:
        """
        The most a title and a reason written for it have together.
        """
        return self.most_words - self.words_beside_texts


# %% the texts


class ShortText(HasWorkReference, NamedPolicyEntry):
    """
    What was written about one piece of work in few words.
    """

    title: str
    """
    What the work is.
    """

    reason: str
    """
    Why it is worth doing.
    """

    written_on: Annotated[date, CalendarDayText()]
    """
    The day they were written.
    """

    written_from: str
    """
    The words they were made from, which :meth:`source_of` gave that day.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.work_name

    @staticmethod
    def source_of(*, task: AssessedTask) -> str:
        """
        :param task: What is known of a piece of work.
        :return: The words its short texts are to be made from: its title and why it
            helps whom.
        """
        reasons = (
            f"{benefit.beneficiary}, {benefit.size}: {benefit.reason}"
            for benefit in task.benefits
        )
        return "\n".join((task.plain_title, *reasons))

    def refuse_over(self, *, limits: FoldedTaskLimits) -> None:
        """
        :param limits: How many words a task shows.
        :raises ShortTextOverLimit: If the texts have more.
        """
        for text, most_words in (
            (self.reason, limits.most_reason_words),
            (f"{self.title} {self.reason}", limits.most_written_words),
        ):
            if len(text.split()) > most_words:
                raise ShortTextOverLimit(
                    work_name=self.written_name, text=text, most_words=most_words
                )


class ShortTexts(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.SHORT_TEXTS.name)
):
    """
    The short texts of every piece of work that has them.
    """

    texts: Annotated[
        tuple[ShortText, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    Each piece of work once.
    """

    @classmethod
    def read_from(cls, *, folder: Path, limits: FoldedTaskLimits | None = None) -> Self:
        """
        :param limits: How many words a task shows, ``None`` for the usual ones.
        :raises ShortTextOverLimit: If a text has more words than there is room for.
        """
        written = super().read_from(folder=folder)
        kept_limits = limits or FoldedTaskLimits()
        for text in written.texts:
            text.refuse_over(limits=kept_limits)
        return written

    @cached_property
    def _text_by_work_name(self) -> dict[str, ShortText]:
        """
        Each text under the name of its work.
        """
        return {text.work_name: text for text in self.texts}

    def text_for(self, *, task: AssessedTask) -> ShortText | None:
        """
        :param task: What is known of a piece of work.
        :return: What was written about it, ``None`` when nothing was or what it was
            made from has changed since.
        """
        text = self._text_by_work_name.get(task.work_name)
        if text is None or text.written_from != ShortText.source_of(task=task):
            return None
        return text
