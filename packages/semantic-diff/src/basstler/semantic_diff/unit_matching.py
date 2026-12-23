"""
Which unit of one file or class is which in its other version.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import cached_property

from basstler.semantic_diff.forms import FormReader
from basstler.semantic_diff.units import NAMED_KINDS, SourceUnit, UnitKind

# %% matches


@dataclass(frozen=True)
class UnitMatch:
    """
    A unit in the two commits.
    """

    base: SourceUnit | None
    """
    The unit in the base, ``None`` when it is new.
    """

    head: SourceUnit | None
    """
    The unit in the head, ``None`` when it is removed.
    """


@dataclass(frozen=True)
class UnitMatcher:
    """
    Matches the units directly in a file or class with those of its other version,
    imports left out.
    """

    base_forms: FormReader
    """
    Writes the forms of the base's file.
    """

    head_forms: FormReader
    """
    Writes the forms of the head's file.
    """

    base: tuple[SourceUnit, ...]
    """
    The units in the base.
    """

    head: tuple[SourceUnit, ...]
    """
    The units in the head.
    """

    @cached_property
    def matches(self) -> tuple[UnitMatch, ...]:
        """
        Each unit of both once: those of the head in its order, then those only the base
        has.
        """
        found: list[UnitMatch] = []
        for key in dict.fromkeys(self.group(unit) for unit in (*self.head, *self.base)):
            if key[0] is not UnitKind.IMPORT:
                found += self.matched(
                    [unit for unit in self.base if self.group(unit) == key],
                    [unit for unit in self.head if self.group(unit) == key],
                )
        return tuple(sorted(found, key=self.position))

    @staticmethod
    def group(unit: SourceUnit) -> tuple[UnitKind, str]:
        """
        :param unit: A unit.
        :return: What a unit must share with it to be another version of it.
        """
        if unit.key.kind in NAMED_KINDS:
            return (unit.key.kind, unit.simple_name)
        return (unit.key.kind, "")

    @staticmethod
    def position(match: UnitMatch) -> tuple[bool, int]:
        """
        :param match: A match.
        :return: What sorts it.
        """
        unit = match.head or match.base
        return (match.head is None, unit.lines.first)

    def matched(
        self, base: Sequence[SourceUnit], head: Sequence[SourceUnit]
    ) -> list[UnitMatch]:
        """
        :param base: Units of the base sharing one group.
        :param head: Those of the head.
        :return: Their matches: the only one with the only one, otherwise the equal
            ones in order and those between them when there are as many.
        """
        if len(base) == len(head) == 1:
            return [UnitMatch(base[0], head[0])]
        matcher = SequenceMatcher(
            None,
            [self.content(self.base_forms, unit) for unit in base],
            [self.content(self.head_forms, unit) for unit in head],
            autojunk=False,
        )
        found: list[UnitMatch] = []
        for _, base_start, base_end, head_start, head_end in matcher.get_opcodes():
            before, after = base[base_start:base_end], head[head_start:head_end]
            if len(before) == len(after):
                found += map(UnitMatch, before, after)
                continue
            found += [UnitMatch(unit, None) for unit in before]
            found += [UnitMatch(None, unit) for unit in after]
        return found

    @staticmethod
    def content(forms: FormReader, unit: SourceUnit) -> Hashable:
        """
        :param forms: Writes the forms of the unit's file.
        :param unit: A unit.
        :return: What makes it equal to another: its code, or the text of a comment.
        """
        form = forms.form(unit)
        return form.comments if unit.key.kind is UnitKind.COMMENT else form.code
