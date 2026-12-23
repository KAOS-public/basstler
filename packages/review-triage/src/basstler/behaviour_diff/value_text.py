"""
Values written as JSON data, as short text a person reads.
"""

from __future__ import annotations

import difflib
import json
from dataclasses import dataclass
from typing import Any

from basstler.behaviour_diff.call_comparison import OutcomePart
from basstler.behaviour_diff.probe.snapshot import (
    BASE_VALUE_FIELD,
    NodeKey,
    NodeKind,
)
from basstler.behaviour_diff.value_difference import ABSENT, ValueDifference

# %% one value


BRACKETS = {
    NodeKind.LIST: ("[", "]"),
    NodeKind.TUPLE: ("(", ")"),
    NodeKind.SET: ("{", "}"),
    NodeKind.FROZEN_SET: ("frozenset(", ")"),
}
"""
What stands around the items of each container.
"""


@dataclass(frozen=True, kw_only=True)
class ValueText:
    """
    Writes values much as Python does, leaving out what is deep inside.
    """

    longest: int = 300
    """
    How many characters are written at most.
    """

    greatest_depth: int = 2
    """
    How deeply nested parts are written.
    """

    def of(self, node: Any) -> str:
        """
        :param node: A value as JSON data.
        :return: Its text.
        """
        text = self.part(node, 0)
        if len(text) <= self.longest:
            return text
        return f"{text[: self.longest]}… ({len(text) - self.longest} more characters)"

    def part(self, node: Any, depth: int) -> str:
        """
        :return: The text of a part nested in *depth* others.
        """
        if isinstance(node, str):
            return json.dumps(node, ensure_ascii=False)
        if not isinstance(node, dict):
            return repr(node)
        if node == ABSENT:
            return "nothing"
        kind = node[NodeKey.KIND]
        name = node.get(NodeKey.TYPE, "").rpartition(":")[2]
        if kind == NodeKind.ENUM_MEMBER:
            return f"{name}.{node[NodeKey.TEXT]}"
        if kind == NodeKind.NAMED:
            return name or node[NodeKey.TYPE].rstrip(":")
        if kind == NodeKind.TEXT_FORM:
            return self.text_form(name, node[NodeKey.TEXT])
        if kind == NodeKind.BYTES:
            return f"b{self.part(node[NodeKey.TEXT], depth)}"
        if kind == NodeKind.LONG_TEXT:
            return self.part(node[NodeKey.TEXT], depth)
        if NodeKey.FIELDS in node:
            return self.instance(name, node[NodeKey.FIELDS], depth)
        if NodeKey.ITEMS in node:
            return self.container(kind, node[NodeKey.ITEMS], depth)
        return f"{name}(…)" if name else "…"

    @staticmethod
    def text_form(name: str, text: str) -> str:
        """
        :return: A value made from one text, a path as the path alone.
        """
        if name.endswith("Path"):
            return text
        return f"re.compile({text.partition(':')[2]!r})" if name == "Pattern" else text

    def instance(self, name: str, fields: dict[str, Any], depth: int) -> str:
        """
        :return: An instance of the class *name*.
        """
        if set(fields) == {BASE_VALUE_FIELD}:
            return self.part(fields[BASE_VALUE_FIELD], depth)
        if fields and depth >= self.greatest_depth:
            return f"{name}(…)"
        written = ", ".join(
            f"{field}={self.part(item, depth + 1)}" for field, item in fields.items()
        )
        return f"{name}({written})"

    def container(self, kind: str, items: list[Any], depth: int) -> str:
        """
        :return: A container and its items.
        """
        if kind == NodeKind.DICTIONARY:
            opening, closing = "{", "}"
            texts = [
                f"{self.part(key, depth + 1)}: {self.part(item, depth + 1)}"
                for key, item in items
            ]
        else:
            opening, closing = BRACKETS[NodeKind(kind)]
            texts = [self.part(item, depth + 1) for item in items]
        if texts and depth >= self.greatest_depth:
            return f"{opening}{len(texts)} items{closing}"
        return f"{opening}{', '.join(texts)}{closing}"


# %% one difference


@dataclass(frozen=True, kw_only=True)
class DifferenceText:
    """
    One difference as a reader sees it.
    """

    part: str
    """
    Which part of what the call did differs.
    """

    before: str
    """
    The part before the change.
    """

    after: str
    """
    The part after the change.
    """

    @classmethod
    def of(cls, difference: ValueDifference) -> DifferenceText:
        """
        :param difference: A difference.
        :return: Its text; of a text of several lines only the lines that differ.
        """
        name = cls.part_name(difference)
        before, after = difference.before, difference.after
        if cls.has_lines(before) and cls.has_lines(after):
            return cls(part=f"{name}, lines", **cls.differing_lines(before, after))
        texts = ValueText()
        before_text, after_text = (
            "no such field"
            if difference.is_field_of_one_side and side == ABSENT
            else texts.of(side)
            for side in (before, after)
        )
        return cls(part=name, before=before_text, after=after_text)

    @staticmethod
    def part_name(difference: ValueDifference) -> str:
        """
        :return: What a reader calls the part: an item one side lacks goes without its
            place, and an effect without its number.
        """
        part, *inner = difference.path
        if part == OutcomePart.EFFECTS and inner:
            last = inner[-1]
            return "what it did besides returning" if last.startswith("[") else last
        ending = ""
        if inner and inner[-1].startswith("[") and difference.is_item_of_one_side:
            inner = inner[:-1]
            ending = ", an item"
        within = "".join(
            step if step.startswith("[") else f".{step}" for step in inner
        ).lstrip(".")
        return f"{part} {within}{ending}" if within else f"{part}{ending}"

    @staticmethod
    def has_lines(node: Any) -> bool:
        """
        :return: Whether a value is a text of several lines.
        """
        return isinstance(node, str) and "\n" in node.strip("\n")

    @staticmethod
    def differing_lines(before: str, after: str) -> dict[str, str]:
        """
        :return: The lines only one side has, by side.
        """
        removed, added = [], []
        for line in difflib.ndiff(before.splitlines(), after.splitlines()):
            if line.startswith("- "):
                removed.append(line[2:])
            elif line.startswith("+ "):
                added.append(line[2:])
        texts = ValueText(longest=1200)
        shown = {"before": "\n".join(removed), "after": "\n".join(added)}
        return {
            side: text[: texts.longest] or "nothing" for side, text in shown.items()
        }


@dataclass(frozen=True, kw_only=True)
class DifferenceTexts:
    """
    All differences of one call as a reader sees them.
    """

    differences: tuple[ValueDifference, ...]
    """
    The differences.
    """

    most: int = 8
    """
    How many are written.
    """

    def texts(self) -> tuple[DifferenceText, ...]:
        """
        :return: The differences, one that returns on one side and raises on the other
            being one difference instead of two.
        """
        by_part = {each.path: each for each in self.differences}
        ending = by_part.get((OutcomePart.ENDING,))
        shown = [each for each in self.differences if each is not ending]
        texts: list[DifferenceText] = []
        if ending is not None:
            value = by_part.get((OutcomePart.VALUE,))
            shown = [each for each in shown if each is not value]
            before, after = (
                (value.before, value.after) if value is not None else (ABSENT, ABSENT)
            )
            written = ValueText()
            texts.append(
                DifferenceText(
                    part="what comes back",
                    before=f"{ending.before} {written.of(before)}",
                    after=f"{ending.after} {written.of(after)}",
                )
            )
        effects = [each for each in shown if self.is_whole_effect(each)]
        shown = [each for each in shown if each not in effects]
        texts.extend(map(DifferenceText.of, shown))
        if effects:
            before, after = (
                "\n".join(map(self.effect_text, sides)) or "nothing"
                for sides in (
                    [each.before for each in effects if each.before != ABSENT],
                    [each.after for each in effects if each.after != ABSENT],
                )
            )
            texts.append(
                DifferenceText(
                    part="what it did besides returning", before=before, after=after
                )
            )
        return tuple(texts[: self.most])

    @staticmethod
    def is_whole_effect(difference: ValueDifference) -> bool:
        """
        :return: Whether a difference is an effect only one side has, or two unlike ones.
        """
        return difference.path[0] == OutcomePart.EFFECTS and len(difference.path) == 2

    @staticmethod
    def effect_text(effect: Any) -> str:
        """
        :param effect: The snapshot of an effect's kind and detail.
        :return: The kind, and what it was done to.
        """
        if NodeKey.FIELDS in effect:
            ((kind, detail),) = effect[NodeKey.FIELDS].items()
        else:
            kind, detail = effect[NodeKey.ITEMS]
        subject = detail
        if isinstance(detail, dict) and detail[NodeKey.KIND] == NodeKind.TUPLE:
            subject = next(iter(detail[NodeKey.ITEMS]), detail)
        return f"{kind}: {ValueText().of(subject)}"
