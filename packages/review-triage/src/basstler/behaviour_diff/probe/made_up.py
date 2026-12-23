"""
New inputs near recorded ones: each differs from a recorded input in one place, by a value
the type hints allow there or another recorded call had there.
"""

from __future__ import annotations

import enum
import json
import random
import types
import typing
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from basstler.behaviour_diff.probe.rebuild import Attempt, NamedThing
from basstler.behaviour_diff.probe.snapshot import (
    CONTAINER_KINDS,
    NodeKey,
    NodeKind,
)

# %% one place


@dataclass(frozen=True)
class Neighbours:
    """
    The values near one recorded value.
    """

    greatest_depth: int = 4
    """
    How deep inside an argument a place may be.
    """

    def of(self, node: Any, hint: Any, depth: int = 0) -> Iterator[Any]:
        """
        :param node: A recorded value as JSON data.
        :param hint: The type hint of its place, ``None`` when there is none.
        :param depth: How deep inside an argument the place is.
        :return: The data of values that differ from it in one place.
        """
        allowed = self.alternatives_of(hint)
        if type(None) in allowed and node is not None:
            yield None
        if isinstance(node, bool):
            yield not node
        elif isinstance(node, int) and not isinstance(node, bool):
            yield from (node + 1, node - 1, 0, -node)
        elif isinstance(node, str):
            yield from self.of_text(node, allowed)
        elif isinstance(node, dict) and depth < self.greatest_depth:
            yield from self.of_node(node, allowed, depth)

    @staticmethod
    def of_text(text: str, allowed: tuple[Any, ...]) -> Iterator[str]:
        """
        :return: Texts near *text*, only the ones listed where a hint lists them.
        """
        literals = [
            choice
            for hint in allowed
            if typing.get_origin(hint) is typing.Literal
            for choice in typing.get_args(hint)
        ]
        if literals:
            yield from literals
            return
        yield from ("", f"{text}x", text[:-1], f" {text}", f"{text}\n", text.upper())
        if text:
            yield text[1:]
            yield text + text

    def of_node(
        self, node: dict[str, Any], allowed: tuple[Any, ...], depth: int
    ) -> Iterator[Any]:
        """
        :return: The neighbours of a container, an enum member or an instance.
        """
        kind = node[NodeKey.KIND]
        if kind == NodeKind.ENUM_MEMBER:
            for name in NamedThing(node[NodeKey.TYPE]).find().__members__:
                yield {**node, NodeKey.TEXT: name}
        elif kind in CONTAINER_KINDS.values() or kind == NodeKind.DICTIONARY:
            yield from self.of_items(node, allowed, depth)
        elif kind == NodeKind.OBJECT:
            hints = self.field_hints(NamedThing(node[NodeKey.TYPE]).find())
            fields = node[NodeKey.FIELDS]
            for name, item in fields.items():
                for changed in self.of(item, hints.get(name), depth + 1):
                    yield {**node, NodeKey.FIELDS: {**fields, name: changed}}

    def of_items(
        self, node: dict[str, Any], allowed: tuple[Any, ...], depth: int
    ) -> Iterator[Any]:
        """
        :return: The neighbours of a container: fewer items, one twice, another order, or
            one item changed.
        """
        items = node[NodeKey.ITEMS]
        if not items:
            return
        is_fixed_tuple = any(
            typing.get_origin(hint) is tuple and Ellipsis not in typing.get_args(hint)
            for hint in allowed
        )
        if not is_fixed_tuple:
            fewer = ([], items[:-1], items[1:], [*items, items[-1]], items[::-1])
            for changed in fewer:
                yield {**node, NodeKey.ITEMS: changed}
        if node[NodeKey.KIND] == NodeKind.DICTIONARY:
            for place, (key, item) in enumerate(items):
                for changed in self.of(item, None, depth + 1):
                    replaced = [*items[:place], [key, changed], *items[place + 1 :]]
                    yield {**node, NodeKey.ITEMS: replaced}
            return
        arguments = [each for hint in allowed for each in typing.get_args(hint)]
        item_hint = arguments[0] if arguments and not is_fixed_tuple else None
        for place, item in enumerate(items):
            for changed in self.of(item, item_hint, depth + 1):
                replaced = [*items[:place], changed, *items[place + 1 :]]
                yield {**node, NodeKey.ITEMS: replaced}

    # %% type hints

    @classmethod
    def alternatives_of(cls, hint: Any) -> tuple[Any, ...]:
        """
        :return: The hints a union joins, or *hint* alone.
        """
        if typing.get_origin(hint) in (typing.Union, types.UnionType):
            return typing.get_args(hint)
        return () if hint is None else (hint,)

    @staticmethod
    def field_hints(owner: type) -> Mapping[str, Any]:
        """
        :return: The type hints of a class's fields, none where they cannot be read.
        """
        hints: dict[str, Any] = {}
        if isinstance(owner, enum.EnumType):
            return hints
        with Attempt():
            hints = typing.get_type_hints(owner)
        return hints


# %% the inputs of one function


@dataclass(frozen=True)
class InputMaker:
    """
    Makes new inputs of one function.
    """

    hints: Mapping[str, Any]
    """
    The type hint of each argument.
    """

    count: int = 60
    """
    How many inputs are made at most.
    """

    randomness: random.Random = field(default_factory=lambda: random.Random(20261223))
    """
    What chooses among the possible inputs, the same way in every run.
    """

    def inputs(self, recorded: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
        """
        :param recorded: The arguments of recorded calls, as JSON data.
        :return: New arguments, none twice and none among the recorded ones.
        """
        recorded = list(recorded)
        known = {json.dumps(arguments, sort_keys=True) for arguments in recorded}
        by_argument: dict[str, dict[str, dict[str, Any]]] = {}
        for arguments in recorded[:12]:
            for name, value in arguments.items():
                others = [other[name] for other in recorded if name in other]
                near = Neighbours().of(value, self.hints.get(name.lstrip("*")))
                for changed in (*others[:12], *near):
                    candidate = {**arguments, name: changed}
                    text = json.dumps(candidate, sort_keys=True)
                    if text not in known:
                        by_argument.setdefault(name, {})[text] = candidate
        return self.spread(by_argument)

    def spread(
        self, by_argument: Mapping[str, Mapping[str, dict[str, Any]]]
    ) -> list[dict[str, Any]]:
        """
        :return: Candidates chosen from each argument in turn, so none crowds out another.
        """
        queues = [list(candidates.values()) for candidates in by_argument.values()]
        for queue in queues:
            self.randomness.shuffle(queue)
        chosen = []
        while len(chosen) < self.count and any(queues):
            chosen.extend(queue.pop() for queue in queues if queue)
        return chosen[: self.count]


