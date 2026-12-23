"""
The usual ratchet: a file in the repository holding the count of each rule per package.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cached_property

from basstler.code_rules.debt.scan import PlacedViolation

# %% the counts


@dataclass(frozen=True, kw_only=True, order=True)
class CountedPlace:
    """
    What one count of the baseline is about.
    """

    rule_name: str
    """
    The rule.
    """

    package: str
    """
    The package, empty for the files at the repository's root.
    """


@dataclass(frozen=True, kw_only=True)
class BaselineFile:
    """
    The text of a baseline file: a line per rule and package that breaks it, holding
    both and the count, with a tab between.
    """

    text: str
    """
    The file's content.
    """

    @classmethod
    def from_counts(cls, *, counts: Mapping[CountedPlace, int]) -> BaselineFile:
        """
        :param counts: The violations of each rule in each package.
        :return: The file holding them, without the zeros.
        """
        return cls(
            text="".join(
                f"{place.rule_name}\t{place.package}\t{count}\n"
                for place, count in sorted(counts.items())
                if count
            )
        )

    @classmethod
    def from_violations(cls, *, violations: Iterable[PlacedViolation]) -> BaselineFile:
        """
        :param violations: Every violation in the repository.
        :return: The file holding their counts.
        """
        return cls.from_counts(
            counts=Counter(
                CountedPlace(
                    rule_name=violation.rule.rule_name, package=violation.package
                )
                for violation in violations
            )
        )

    @cached_property
    def counts(self) -> Mapping[CountedPlace, int]:
        """
        The count of each rule and package the file has a line for.
        """
        counts = {}
        for line in self.text.splitlines():
            rule_name, package, count = line.split("\t")
            counts[CountedPlace(rule_name=rule_name, package=package)] = int(count)
        return counts

    def verdict_on(self, *, counted: BaselineFile) -> BaselineVerdict:
        """
        :param counted: What the code holds now.
        :return: Where that differs from this file.
        """
        places = sorted({*self.counts, *counted.counts})
        changes = {
            place: counted.counts.get(place, 0) - self.counts.get(place, 0)
            for place in places
        }
        return BaselineVerdict(
            raised=tuple(place for place, change in changes.items() if change > 0),
            to_lower=tuple(place for place, change in changes.items() if change < 0),
        )


@dataclass(frozen=True, kw_only=True)
class BaselineVerdict:
    """
    Where the code and its baseline file disagree.
    """

    raised: tuple[CountedPlace, ...]
    """
    Where the code holds more violations than the file allows.
    """

    to_lower: tuple[CountedPlace, ...]
    """
    Where the code holds fewer, so the file must be lowered in the same change.
    """

    @property
    def passes(self) -> bool:
        """
        Whether the code and the file agree.
        """
        return not self.raised and not self.to_lower
