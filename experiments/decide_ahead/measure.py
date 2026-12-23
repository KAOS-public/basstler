"""
Recompute every number of the report from ``data/``::

    python -m experiments.decide_ahead.measure older newer
"""

from __future__ import annotations

import logging
import sys
from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from statistics import NormalDist, median

from basstler.orchestration.question_sorting import Handling
from basstler.standard_streams import StandardStreamHandler
from experiments.decide_ahead.past_questions import (
    Part,
    PastChoice,
    PastQuestion,
    RecommendationKind,
    UndoReach,
    WrittenDecision,
)

logger = logging.getLogger(__name__)
"""
What the numbers are printed through.
"""

# %% the ways to sort


class Sorter(ABC):
    """
    A way to sort choices before the owner has answered.
    """

    @abstractmethod
    def handling(self, *, choice: PastChoice) -> Handling:
        """
        :param choice: The choice, of which only the facts may be read.
        :return: What a session would have done with it.
        """


class PlainRival(Sorter):
    """
    Always start with the recommended option, unless the subject is on the never list.
    """

    def handling(self, *, choice: PastChoice) -> Handling:
        if (
            choice.facts.concerns
            or choice.facts.recommendation is RecommendationKind.NONE
        ):
            return Handling.WAIT
        return Handling.START


class ReservedList(PlainRival):
    """
    What basstler already does: the choices its delegation reserves wait too.
    """

    def handling(self, *, choice: PastChoice) -> Handling:
        if choice.facts.reserved:
            return Handling.WAIT
        return super().handling(choice=choice)


class FirstRules(ReservedList):
    """
    The rules as the hypotheses first stated them.
    """

    def handling(self, *, choice: PastChoice) -> Handling:
        if (
            choice.facts.only_owner_knows
            or choice.facts.undo is not UndoReach.SAME_BRANCH
            or super().handling(choice=choice) is Handling.WAIT
        ):
            return Handling.WAIT
        if choice.facts.settled_by_rule or not choice.facts.seen_by_users:
            return Handling.DECIDE
        return Handling.START


class SettledRules(Sorter):
    """
    The rules of the ``decide-ahead`` command.
    """

    def handling(self, *, choice: PastChoice) -> Handling:
        return choice.past_question.sorting_rule.handling


# %% counting


@dataclass(frozen=True, kw_only=True)
class Share:
    """
    A part of a whole, with how sure the share is.
    """

    count: int
    """
    How many have the property.
    """

    total: int
    """
    How many were looked at.
    """

    @classmethod
    def of_changed(cls, *, choices: Iterable[PastChoice]) -> Share:
        """
        :param choices: Choices whose outcome is known.
        :return: The share the owner wanted otherwise.
        """
        outcomes = [choice.was_changed for choice in choices]
        return cls(count=sum(outcomes), total=len(outcomes))

    def __str__(self) -> str:
        if not self.total:
            return "0 of 0"
        z = NormalDist().inv_cdf(0.975)
        rate = self.count / self.total
        center = rate + z**2 / (2 * self.total)
        spread = (
            z * (rate * (1 - rate) / self.total + z**2 / (4 * self.total**2)) ** 0.5
        )
        scale = 1 + z**2 / self.total
        return (
            f"{self.count} of {self.total} ({rate:.0%}, 95% range "
            f"{(center - spread) / scale:.0%} to {(center + spread) / scale:.0%})"
        )


def hours(durations: list[timedelta]) -> str:
    """
    :param durations: Some lengths of time.
    :return: Their median and sum, in hours.
    """
    if not durations:
        return "none"
    seconds = [duration.total_seconds() for duration in durations]
    return (
        f"{len(seconds)} times, median {median(seconds) / 3600:.1f} h, "
        f"sum {sum(seconds) / 3600:.0f} h"
    )


# %% the report of one half


@dataclass(frozen=True, kw_only=True)
class PartMeasures:
    """
    The numbers of one part of the data.
    """

    questions: tuple[PastQuestion, ...]
    """
    The questions of the part.
    """

    decisions: tuple[WrittenDecision, ...]
    """
    The written-down decisions of the part.
    """

    def print_all(self) -> None:
        """
        Print every number of the part.
        """
        known = [q for q in self.questions if q.was_changed is not None]
        answered = [q for q in known if q.owner_answered]
        logger.info(
            f"{len(self.questions)} questions, {len(known)} with a recommendation and "
            f"a known end, {len(answered)} of them with the owner's word seen"
        )
        logger.info(f"H1 changed, word seen: {Share.of_changed(choices=answered)}")
        logger.info(f"   changed, every known end: {Share.of_changed(choices=known)}")
        unread = [q for q in answered if not q.answer.read_by_author_before]
        logger.info(
            f"   changed, word seen, not read before: "
            f"{Share.of_changed(choices=unread)}"
        )
        for sample, choices in (
            ("word seen", answered),
            ("every known end", known),
            ("written decisions", self.decisions),
        ):
            logger.info(f"H2/H4/H5 on: {sample}")
            for sorter in (PlainRival(), ReservedList(), FirstRules(), SettledRules()):
                self._print_sorted(sorter=sorter, choices=choices)
        self._print_all_sorted()
        self._print_times(answered=answered)

    @staticmethod
    def _print_sorted(*, sorter: Sorter, choices: Iterable[PastChoice]) -> None:
        """
        :param sorter: The way to sort.
        :param choices: Choices whose outcome is known.
        """
        by_handling = {
            handling: [c for c in choices if sorter.handling(choice=c) is handling]
            for handling in Handling
        }
        ahead = by_handling[Handling.DECIDE] + by_handling[Handling.START]
        logger.info(
            f"  {type(sorter).__name__}: ahead changed {Share.of_changed(choices=ahead)}"
        )
        for handling, sorted_choices in by_handling.items():
            changed = Share.of_changed(choices=sorted_choices)
            logger.info(f"    {handling}: {changed.count}/{changed.total} changed")

    def _print_all_sorted(self) -> None:
        """
        Print how the settled rules sort every question, answered or not.
        """
        handlings = [SettledRules().handling(choice=q) for q in self.questions]
        logger.info(
            "All questions by the settled rules: "
            + ", ".join(f"{h} {handlings.count(h)}" for h in Handling)
        )

    @staticmethod
    def _print_times(*, answered: list[PastQuestion]) -> None:
        """
        :param answered: The questions with the owner's word seen.
        """
        for changed in (False, True):
            chosen = [
                q
                for q in answered
                if q.was_changed is changed and q.waiting_time is not None
            ]
            logger.info(
                f"H3 {'changed' if changed else 'taken'}: waited "
                f"{hours([q.waiting_time for q in chosen])}; redone in "
                f"{hours([q.redoing_time for q in chosen if q.redoing_time])}; "
                "redone faster than waited: "
                f"{sum(q.redoing_time < q.waiting_time for q in chosen if q.redoing_time)}"
            )


def main(*, parts: tuple[Part, ...]) -> None:
    """
    :param parts: The parts to measure, each on its own.
    """
    for part in parts:
        logger.info(f"\n== {part} ==")
        PartMeasures(
            questions=tuple(q for q in PastQuestion.read_all() if q.part is part),
            decisions=tuple(d for d in WrittenDecision.read_all() if d.part is part),
        ).print_all()


if __name__ == "__main__":
    logger.addHandler(StandardStreamHandler())
    logger.setLevel(logging.INFO)
    main(parts=tuple(Part(argument) for argument in sys.argv[1:]))
