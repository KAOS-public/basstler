"""
The drawn comparisons in the sets the page asks one after another.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from datetime import date
from functools import cached_property
from itertools import count, groupby, islice
from pathlib import Path

from pydantic import TypeAdapter

from basstler.recommender.page_document import PageDocumentNamed, PageDocumentPath
from basstler.recommender.page_documents import PageWritten, PairDocument
from basstler.text_file import TextFile

# %% what was drawn


class DrawnComparison(PageWritten):
    """
    One comparison in the words the page shows, as it was described once.
    """

    path: PageDocumentNamed
    """
    Its document, which the key names it by.
    """

    data: PairDocument
    """
    What the document holds, before a set is chosen for it.
    """

    @classmethod
    def every_one_in(cls, *, file: Path) -> tuple[DrawnComparison, ...]:
        """
        :param file: The described comparisons, in the order to ask them.
        :raises pydantic.ValidationError: If the file is broken.
        :return: The comparisons.
        """
        return TypeAdapter(tuple[DrawnComparison, ...]).validate_python(
            json.loads(TextFile(path=file).read())
        )


# %% the names of sets


@dataclass(frozen=True, kw_only=True)
class SetName:
    """
    The name of a set, by which the page puts the sets in order.
    """

    text: str
    """
    The name.
    """

    @cached_property
    def place(self) -> tuple[tuple[bool, int, str], ...]:
        """
        What sorts it among the others: each run of digits counts as a number.
        """
        runs = [
            (is_number, "".join(letters))
            for is_number, letters in groupby(self.text, key=str.isdecimal)
        ]
        return tuple(
            (not is_number, int(run) if is_number else 0, "" if is_number else run)
            for is_number, run in runs
        )

    def successor_on(self, *, day: date) -> SetName:
        """
        :param day: The day a set is made.
        :return: The first name of the day that sorts after this one, else this name
            with a number behind it.
        """
        of_day = SetName(text=f"{day}-1")
        if of_day.place > self.place:
            return of_day
        stem, _, number = self.text.rpartition("-")
        if stem and number.isdecimal():
            return SetName(text=f"{stem}-{int(number) + 1}")
        return SetName(text=f"{self.text}-2")


# %% the sets


@dataclass(frozen=True, kw_only=True)
class ComparisonSets:
    """
    The comparisons the page has, and those it can still get.
    """

    drawn: tuple[DrawnComparison, ...]
    """
    Every one drawn, in the order to ask them.
    """

    shown: dict[PageDocumentPath, PairDocument]
    """
    Those the page has.
    """

    answered_identifiers: frozenset[str]
    """
    The names of those the owner answered.
    """

    size: int = 12
    """
    How many comparisons one set holds, which is as many as the page asks a day.
    """

    @property
    def is_next_there(self) -> bool:
        """
        Whether the page has a set the owner did not begin.
        """
        begun_sets = {
            pair.set
            for path, pair in self.shown.items()
            if path.identifier in self.answered_identifiers
        }
        return any(pair.set not in begun_sets for pair in self.shown.values())

    def next_on(self, *, day: date) -> dict[PageDocumentPath, PairDocument]:
        """
        :param day: A day.
        :return: The comparisons the page gets on it, as one set after all others; none
            while it has a set the owner did not begin.
        """
        if self.is_next_there:
            return {}
        new = islice(
            (drawn for drawn in self.drawn if drawn.path not in self.shown), self.size
        )
        names = [SetName(text=pair.set or "") for pair in self.shown.values()]
        name = max(
            names, key=lambda shown: shown.place, default=SetName(text="")
        ).successor_on(day=day)
        return {
            drawn.path: replace(drawn.data, set=name.text, order=order)
            for order, drawn in zip(count(1), new)
        }
