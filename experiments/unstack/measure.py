"""
Recompute every number of ``REPORT.md`` from the files in ``data/``.

Usage: ``python measure.py``.
"""

from __future__ import annotations

import json
from collections.abc import Collection
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any

from cases import Half, Question
from prove import ProvenForm

from basstler.text_file import TextFile
from basstler.unstack.partial_placement import LARGEST_SHARE

LINES_READ_AT_ONCE = 400
"""
The longest change one person reads at once.
"""


@dataclass(frozen=True, kw_only=True)
class Share:
    """
    How many of some cases a claim holds for.
    """

    holding: int
    """
    Those it holds for.
    """

    total: int
    """
    All of them.
    """

    def __str__(self) -> str:
        """
        :return: Both numbers, and the percentage where there are cases.
        """
        percentage = f" ({self.holding / self.total:.0%})" if self.total else ""
        return f"{self.holding} of {self.total}{percentage}"

    @classmethod
    def of_cases(cls, *, holds: Collection[bool]) -> Share:
        """
        :param holds: For each case whether the claim holds.
        :return: Their share.
        """
        return cls(holding=sum(holds), total=len(holds))


@dataclass(frozen=True, kw_only=True)
class Measurement:
    """
    The recorded answers and proofs, counted.
    """

    data: Path = Path(__file__).parent / "data"
    """
    Where they are.
    """

    @cached_property
    def needs(self) -> list[dict[str, Any]]:
        """
        What steps 1 and 2 said of each change.
        """
        return self._read(name="needs.jsonl")

    @cached_property
    def proofs(self) -> dict[tuple[str, int, str], dict[str, Any]]:
        """
        What step 3 said, by question, number and the form that was proven.
        """
        return {
            (proof["question"], proof["number"], proof["form"]): proof
            for proof in self._read(name="proofs.jsonl")
        }

    def lines(self) -> list[str]:
        """
        :return: Every number, a line each.
        """
        return [
            *self._alone(),
            *self._prediction(),
            *self._smallest_sets(),
            *self._by_name(),
            *self._small_parts(),
        ]

    def _alone(self) -> list[str]:
        """
        :return: How many apply and are proven alone, by question.
        """
        lines = []
        for question in (Question.MAIN, Question.START, Question.PAST):
            cases = self._of(question=question)
            applying = [need for need in cases if "missing" in need["alone"]]
            proven = [need for need in applying if self._is_proven(need=need)]
            lines += [
                f"{question}: git applies {Share(holding=len(applying), total=len(cases))}: "
                f"{[need['number'] for need in applying]}",
                f"{question}: proven alone {Share(holding=len(proven), total=len(cases))}: "
                f"{[(need['number'], need['lines']) for need in proven]}",
                f"{question}: proven with at most {LINES_READ_AT_ONCE} lines: "
                f"{sum(need['lines'] <= LINES_READ_AT_ONCE for need in proven)}",
            ]
        return lines

    def _prediction(self) -> list[str]:
        """
        :return: How often step 2, and git alone, name the result of step 3.
        """
        lines = []
        for half in Half:
            tried = [
                need
                for need in self.needs
                if need["half"] == half
                and (need["question"], need["number"], ProvenForm.ALONE) in self.proofs
            ]
            proven = [self._is_proven(need=need) for need in tried]
            step_two = Share.of_cases(
                holds=[
                    need["stands_alone"] == proves
                    for need, proves in zip(tried, proven, strict=True)
                ]
            )
            lines += [
                f"{half}: step 2 is right in {step_two}, "
                f"git alone in {Share.of_cases(holds=proven)}"
            ]
        return lines

    def _smallest_sets(self) -> list[str]:
        """
        :return: How often the smallest set is shorter than the chain, and how often the
            one directly below suffices.
        """
        lines = []
        for question in (Question.MAIN, Question.START):
            cases = self._of(question=question)
            rest = [
                need
                for need in cases
                if not need["stands_alone"]
                and not need["collides"]
                and len(need["below"]) > 1
            ]
            shorter = [len(need["needed"]) < len(need["below"]) for need in rest]
            nearest = [need["stands_on_the_one_below"] for need in rest]
            lines += [
                f"{question}: collide with the target itself "
                f"{Share.of_cases(holds=[need['collides'] for need in cases])}",
                f"{question}: set shorter than the chain {Share.of_cases(holds=shorter)}; "
                f"the one directly below suffices {Share.of_cases(holds=nearest)}",
            ]
        return [*lines, self._proven_in(form=ProvenForm.NEEDED)]

    def _proven_in(self, *, form: ProvenForm) -> str:
        """
        :param form: A form of a change.
        :return: How many of those tried in it are proven, and which.
        """
        tried = [proof for proof in self.proofs.values() if proof["form"] == form]
        proven = [proof["number"] for proof in tried if proof["proves"]]
        return (
            f"proven in the form {form}: "
            f"{Share(holding=len(proven), total=len(tried))}: {proven}"
        )

    def _by_name(self) -> list[str]:
        """
        :return: How many build by name on something below, and on how much of it.
        """
        cases = self._of(question=Question.START)
        by_number = {need["number"]: need for need in cases}
        nothing = [need["number"] for need in cases if not need["needed_by_name"]]
        shorter = [
            len(self._reached_by_name(need=need, by_number=by_number))
            < len(need["below"])
            for need in cases
            if len(need["below"]) > 1
        ]
        return [
            f"start: build on nothing below by name "
            f"{Share(holding=len(nothing), total=len(cases))}: {nothing}",
            f"start: by name, need less than the chain {Share.of_cases(holds=shorter)}",
        ]

    def _reached_by_name(
        self, *, need: dict[str, Any], by_number: dict[int, dict[str, Any]]
    ) -> set[int]:
        """
        :param need: What one change needs.
        :param by_number: What each needs.
        :return: Those below it needs by name, with those they need in turn.
        """
        reached: set[int] = set()
        waiting = [need]
        while waiting:
            direct = {one["number"] for one in waiting.pop()["needed_by_name"]}
            waiting += [
                by_number[number] for number in direct - reached if number in by_number
            ]
            reached |= direct
        return reached

    def _small_parts(self) -> list[str]:
        """
        :return: How many stand once a small part of their lines is left out.
        """
        lines = []
        for question in (Question.MAIN, Question.START):
            waiting = {
                need["number"]
                for need in self._of(question=question)
                if not need["stands_alone"]
            }
            parts = [
                part
                for part in self._read(name="small_parts.jsonl")
                if part["question"] == question and part["number"] in waiting
            ]
            small = [part["number"] for part in parts if part["share"] <= LARGEST_SHARE]
            lines.append(
                f"{question}: stand but for a small part "
                f"{Share(holding=len(small), total=len(parts))}: {small}"
            )
        return [*lines, self._proven_in(form=ProvenForm.PARTIAL)]

    def _is_proven(self, *, need: dict[str, Any]) -> bool:
        """
        :param need: What steps 1 and 2 said of a change.
        :return: Whether step 3 proved it alone; one it did not run on counts as not.
        """
        key = (need["question"], need["number"], ProvenForm.ALONE)
        return key in self.proofs and self.proofs[key]["proves"]

    def _of(self, *, question: Question) -> list[dict[str, Any]]:
        """
        :param question: Where the changes were put.
        :return: What steps 1 and 2 said of them, by number.
        """
        return sorted(
            (need for need in self.needs if need["question"] == question),
            key=lambda need: need["number"],
        )

    def _read(self, *, name: str) -> list[dict[str, Any]]:
        """
        :param name: A file of :attr:`data` with one JSON object a line.
        :return: Its objects.
        """
        lines = TextFile(path=self.data / name).read().splitlines()
        return [json.loads(line) for line in lines]


if __name__ == "__main__":
    print("\n".join(Measurement().lines()))
