"""
Where two values written as JSON data differ, once what belongs to one run alone is left out.
"""

from __future__ import annotations

import difflib
import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from typing import Any

from basstler.behaviour_diff.probe.snapshot import NodeKey, NodeKind
from basstler.regular_expression import (
    CharacterClass,
    CharacterRange,
    CharacterSet,
    RegularExpression,
)

# %% text that belongs to one run


class RunText(StrEnum):
    """
    What text belonging to one run alone is shown as.
    """

    TEMPORARY_FOLDER = "<temporary folder>"
    ADDRESS = "<address>"
    RANDOM_NAME = "<random name>"


@dataclass(frozen=True, kw_only=True)
class RunTextRemover:
    """
    Replaces the text that is different in every run by a fixed word.
    """

    places: tuple[tuple[str, str], ...]
    """
    Each text that belongs to one run alone, and what it is shown as.
    """

    @cached_property
    def patterns(self) -> tuple[tuple[Any, str], ...]:
        """
        Each pattern of such text, and what it is shown as.
        """
        random_character = CharacterSet.any_of(
            CharacterRange.ASCII_LOWERCASE_LETTER, CharacterClass.DIGIT, "_"
        )
        numbers = CharacterClass.DIGIT.one_or_more()
        test_folder = RegularExpression.sequence(
            RunText.TEMPORARY_FOLDER,
            "/",
            numbers,
            RegularExpression.sequence("/popen-gw", numbers).optional(),
        )
        random_name = RegularExpression.sequence(
            "/tmp", random_character.repeated(minimum=8, maximum=8)
        )
        address = RegularExpression.sequence(
            "0x",
            CharacterSet.any_of("abcdef", CharacterClass.DIGIT).repeated(
                minimum=8, maximum=16
            ),
        )
        return (
            (test_folder.compiled(), RunText.TEMPORARY_FOLDER),
            (random_name.compiled(), f"/{RunText.RANDOM_NAME}"),
            (address.compiled(), RunText.ADDRESS),
        )

    def text(self, text: str) -> str:
        """
        :return: *text* without what belongs to its run.
        """
        if "/" not in text and "0x" not in text:
            return text
        for place, word in self.places:
            text = text.replace(place, word)
        for pattern, word in self.patterns:
            text = pattern.sub(word, text)
        return text

    def value(self, node: Any) -> Any:
        """
        :param node: JSON data.
        :return: The same data without what belongs to its run, a member of an enum of
            texts or numbers being the text or number: what gets it sees no difference.
        """
        if isinstance(node, str):
            return self.text(node)
        if isinstance(node, list):
            return [self.value(item) for item in node]
        if not isinstance(node, dict):
            return node
        cleaned = {key: self.value(item) for key, item in node.items()}
        if NodeKey.VALUE in cleaned:
            return cleaned[NodeKey.VALUE]
        if cleaned.get(NodeKey.KIND) in (NodeKind.SET, NodeKind.FROZEN_SET):
            cleaned[NodeKey.ITEMS].sort(key=json.dumps)
        return cleaned


# %% one difference


ABSENT = {NodeKey.KIND: "absent"}
"""
What stands on the side that does not have a part.
"""

type ValuePath = tuple[str, ...]
"""
The names and places that lead to a part of a value.
"""


@dataclass(frozen=True, kw_only=True)
class ValueDifference:
    """
    One part in which two values differ.
    """

    path: ValuePath
    """
    Where the part is.
    """

    before: Any
    """
    The part in the first value, :data:`ABSENT` where it has none.
    """

    after: Any
    """
    The part in the second value, :data:`ABSENT` where it has none.
    """

    is_field_of_one_side: bool = False
    """
    Whether the part is a field only one side's class has.
    """

    @property
    def is_item_of_one_side(self) -> bool:
        """
        Whether the part is an item only one side's container has.
        """
        return not self.is_field_of_one_side and ABSENT in (self.before, self.after)

    def is_covered_by(self, other: ValueDifference) -> bool:
        """
        :return: Whether the part lies within that of *other*, or both are items that come
            and go in one container, such as those kept by a process's number.
        """
        if self.path[: len(other.path)] == other.path:
            return True
        return (
            self.path[:-1] == other.path[:-1]
            and self.is_item_of_one_side
            and other.is_item_of_one_side
        )

    def overlaps(self, path: ValuePath) -> bool:
        """
        :return: Whether *path* leads to the part, into it, or to a value holding it.
        """
        shared = min(len(path), len(self.path))
        return path[:shared] == self.path[:shared]


# %% comparing


@dataclass(frozen=True, kw_only=True)
class ValueComparison:
    """
    Two values to compare.
    """

    before: Any
    """
    The first, as JSON data.
    """

    after: Any
    """
    The second, as JSON data.
    """

    path: ValuePath = field(default=())
    """
    Where they are in the values holding them.
    """

    def differences(self) -> Iterator[ValueDifference]:
        """
        :return: The smallest parts in which they differ.
        """
        before, after = self.before, self.after
        if type(before) is type(after) and before == after:
            return
        if (
            not isinstance(before, dict)
            or not isinstance(after, dict)
            or before.get(NodeKey.KIND) != after.get(NodeKey.KIND)
            or before.get(NodeKey.TYPE) != after.get(NodeKey.TYPE)
        ):
            yield ValueDifference(path=self.path, before=before, after=after)
        elif NodeKey.FIELDS in before:
            yield from self.named_differences(
                before[NodeKey.FIELDS], after[NodeKey.FIELDS], are_fields=True
            )
        elif before[NodeKey.KIND] == NodeKind.DICTIONARY:
            yield from self.named_differences(
                self.by_key(before), self.by_key(after), are_fields=False
            )
        elif NodeKey.ITEMS in before:
            yield from self.item_differences(
                before[NodeKey.ITEMS], after[NodeKey.ITEMS]
            )
        else:
            yield ValueDifference(path=self.path, before=before, after=after)

    @staticmethod
    def by_key(node: dict[str, Any]) -> dict[str, Any]:
        """
        :return: The items of a dictionary by their keys as text.
        """
        return {
            key if isinstance(key, str) else json.dumps(key): item
            for key, item in node[NodeKey.ITEMS]
        }

    def named_differences(
        self, before: dict[str, Any], after: dict[str, Any], *, are_fields: bool
    ) -> Iterator[ValueDifference]:
        """
        :return: The differences of parts that have a name.
        """
        for name in {**before, **after}:
            path = (*self.path, name)
            if name in before and name in after:
                yield from ValueComparison(
                    before=before[name], after=after[name], path=path
                ).differences()
                continue
            yield ValueDifference(
                path=path,
                before=before.get(name, ABSENT),
                after=after.get(name, ABSENT),
                is_field_of_one_side=are_fields,
            )

    def item_differences(
        self, before: list[Any], after: list[Any]
    ) -> Iterator[ValueDifference]:
        """
        :return: The differences of parts that have a place, items added or removed being
            told from changed ones.
        """
        if len(before) == len(after):
            for place, (first, second) in enumerate(zip(before, after, strict=True)):
                yield from ValueComparison(
                    before=first, after=second, path=(*self.path, f"[{place}]")
                ).differences()
            return
        matcher = difflib.SequenceMatcher(
            None, list(map(json.dumps, before)), list(map(json.dumps, after)), False
        )
        for tag, first, last, other_first, other_last in matcher.get_opcodes():
            if tag == "equal":
                continue
            for offset in range(max(last - first, other_last - other_first)):
                was, now = first + offset, other_first + offset
                yield from ValueComparison(
                    before=before[was] if was < last else ABSENT,
                    after=after[now] if now < other_last else ABSENT,
                    path=(*self.path, f"[{was if was < last else now}]"),
                ).differences()
