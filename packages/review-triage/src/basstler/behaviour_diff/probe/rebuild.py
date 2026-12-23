"""
Values made again from the JSON data :mod:`basstler.behaviour_diff.probe.snapshot` writes.
"""

from __future__ import annotations

import dataclasses
import datetime
import importlib
import inspect
import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from functools import cached_property, reduce
from types import FunctionType, TracebackType
from typing import Any
from uuid import UUID

from basstler.behaviour_diff.probe.snapshot import (
    BASE_VALUE_FIELD,
    CONTAINER_KINDS,
    NodeKey,
    NodeKind,
)

# %% ending a call without ending the program


class Attempt:
    """
    A block whose exception is kept instead of ending the program, as the code compared
    may raise anything.

    .. note:: The only place of the probe where an exception is held back.
    """

    error: BaseException | None = None
    """
    What the block raised.
    """

    def __enter__(self) -> Attempt:
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        self.error = error
        return True


# %% why a value cannot be made


class RebuildObstacle(StrEnum):
    """
    Why an argument cannot be made again.
    """

    UNREADABLE = "it holds a value whose content cannot be read"
    TOO_LARGE = "it is too large to be kept whole"
    HOLDS_ITSELF = "it holds itself"
    LOCAL_CLASS = "its class or function is defined inside a function"
    MISSING_FIELD = (
        "its class has a field here that the recorded value has no value for"
    )


@dataclass
class ValueNotRebuilt(Exception):
    """
    Raised for data no value can be made from.
    """

    obstacle: RebuildObstacle
    """
    What stands in the way.
    """

    type_name: str = ""
    """
    The class of the value, where it is known.
    """


OBSTACLES = {
    NodeKind.OPAQUE: RebuildObstacle.UNREADABLE,
    NodeKind.CUT: RebuildObstacle.TOO_LARGE,
    NodeKind.LONG_TEXT: RebuildObstacle.TOO_LARGE,
    NodeKind.SEEN: RebuildObstacle.HOLDS_ITSELF,
}
"""
The kinds no value is made from.
"""

# %% making values


@dataclass(frozen=True)
class NamedThing:
    """
    A class, function or module by its module and qualified name.
    """

    name: str
    """
    The module and qualified name, with a colon between them.
    """

    def find(self) -> Any:
        """
        :return: What the name stands for in this process.
        """
        module, _, qualified_name = self.name.partition(":")
        if "<" in qualified_name:
            raise ValueNotRebuilt(RebuildObstacle.LOCAL_CLASS, self.name)
        parts = qualified_name.split(".") if qualified_name else []
        return reduce(inspect.getattr_static, parts, importlib.import_module(module))

    def function(self) -> FunctionType:
        """
        :return: The function itself, taken out of what its decorators made of it.
        """
        found = self.find()
        while not self.is_function_itself(found):
            found = self.unwrapped(found)
        return found

    def is_function_itself(self, found: Any) -> bool:
        """
        :return: Whether *found* is the function written under that name.
        """
        return (
            isinstance(found, FunctionType)
            and found.__code__.co_qualname == self.name.partition(":")[2]
        )

    @staticmethod
    def unwrapped(found: Any) -> Any:
        """
        :return: What one decorator was given.
        """
        if isinstance(found, property):
            return found.fget
        if isinstance(found, cached_property):
            return found.func
        if isinstance(found, staticmethod | classmethod):
            return found.__func__
        if hasattr(found, "__wrapped__"):
            return found.__wrapped__
        if hasattr(found, "fget"):
            return found.fget
        raise ValueNotRebuilt(RebuildObstacle.LOCAL_CLASS, repr(type(found)))


def rebuild(node: Any) -> Any:
    """
    :param node: JSON data of a value.
    :return: A new value like it.
    """
    if not isinstance(node, dict):
        return node
    kind = node[NodeKey.KIND]
    if kind in OBSTACLES:
        raise ValueNotRebuilt(OBSTACLES[kind], node.get(NodeKey.TYPE, ""))
    for container, container_kind in CONTAINER_KINDS.items():
        if kind == container_kind:
            return container(map(rebuild, node[NodeKey.ITEMS]))
    if kind == NodeKind.DICTIONARY:
        return {rebuild(key): rebuild(item) for key, item in node[NodeKey.ITEMS]}
    if kind == NodeKind.BYTES:
        return rebuild(node[NodeKey.TEXT]).encode("latin-1")
    found = NamedThing(node[NodeKey.TYPE]).find()
    if kind == NodeKind.NAMED:
        return found.__func__ if isinstance(found, staticmethod) else found
    if kind == NodeKind.ENUM_MEMBER:
        return found[node[NodeKey.TEXT]]
    if kind == NodeKind.TEXT_FORM:
        return from_text(found, node[NodeKey.TEXT])
    return instance(found, node[NodeKey.FIELDS])


def from_text(owner: type, text: str) -> Any:
    """
    :param owner: The class of the value.
    :param text: The text it was written as.
    :return: The value.
    """
    if owner is re.Pattern:
        flags, _, pattern = text.partition(":")
        return re.compile(pattern, int(flags) & ~re.DEBUG)
    makers: dict[str, Callable[..., Any]] = {
        "datetime": datetime,  # type: ignore[dict-item]
        "Decimal": Decimal,
        "UUID": UUID,
        "range": range,
    }
    if owner.__module__ in ("datetime", "decimal", "uuid") or owner is range:
        return eval(text, makers)  # the text is a repr of one of these classes
    return owner(text)


def instance(owner: type, fields: dict[str, Any]) -> Any:
    """
    :param owner: The class of the value.
    :param fields: The value's fields as JSON data.
    :return: An instance with those fields, made without running the class's own code. A
        dataclass of the other commit may have more or fewer fields: one unknown here is
        left out, and one unknown there gets its default.
    """
    values = {name: rebuild(item) for name, item in fields.items()}
    if issubclass(owner, BaseException):
        made = owner.__new__(owner, *values.pop("args", ()))
    elif BASE_VALUE_FIELD in values:
        made = owner.__new__(owner, values[BASE_VALUE_FIELD])
        base_value = values.pop(BASE_VALUE_FIELD)
        if isinstance(made, dict):
            made.update(base_value)
        elif isinstance(made, list):
            made.extend(base_value)
    else:
        made = object.__new__(owner)
    if dataclasses.is_dataclass(owner):
        declared = {each.name for each in dataclasses.fields(owner)}
        values = {
            **defaults_of(owner, set(values)),
            **{name: item for name, item in values.items() if name in declared},
        }
    for name, item in values.items():
        object.__setattr__(made, name, item)
    return made


def defaults_of(owner: type, known: set[str]) -> dict[str, Any]:
    """
    :param owner: A dataclass.
    :param known: The names of the fields a value is known for.
    :return: The default of each other field, which a caller of the time would have left
        out.
    """
    defaults = {}
    for each in dataclasses.fields(owner):
        if each.name in known:
            continue
        if each.default is not dataclasses.MISSING:
            defaults[each.name] = each.default
        elif each.default_factory is not dataclasses.MISSING:
            defaults[each.name] = each.default_factory()
        else:
            raise ValueNotRebuilt(
                RebuildObstacle.MISSING_FIELD, f"{owner.__qualname__}.{each.name}"
            )
    return defaults
