"""
Values as plain JSON data: without running any code of the values themselves, so looking
at a value never changes what the program does.
"""

from __future__ import annotations

import hashlib
import json
import re
import types
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from enum import Enum, StrEnum
from functools import cached_property
from pathlib import PurePath
from typing import Any
from uuid import UUID

# %% the format


class NodeKey(StrEnum):
    """
    The keys of a value written as a JSON object.
    """

    KIND = "$"
    """
    Which :class:`NodeKind` the object is.
    """

    TYPE = "type"
    """
    The module and qualified name of the value's class, or of the named thing itself.
    """

    ITEMS = "items"
    FIELDS = "fields"
    TEXT = "text"
    VALUE = "value"
    """
    The text or number an enum member stands for.
    """

    LENGTH = "length"
    DIGEST = "digest"


class NodeKind(StrEnum):
    """
    What a value written as a JSON object is.
    """

    LIST = "list"
    TUPLE = "tuple"
    SET = "set"
    FROZEN_SET = "frozenset"
    DICTIONARY = "dict"
    BYTES = "bytes"
    LONG_TEXT = "long text"
    ENUM_MEMBER = "enum member"
    OBJECT = "object"
    """
    An instance of a class, by its fields.
    """

    TEXT_FORM = "text form"
    """
    A value its class makes again from one text, such as a path.
    """

    NAMED = "named"
    """
    A class, function or module, by its name.
    """

    OPAQUE = "opaque"
    """
    A value whose content cannot be read, such as an open file.
    """

    SEEN = "seen"
    """
    An object that holds itself, where it is met again.
    """

    CUT = "cut"
    """
    What is left out because the value is too large.
    """


CONTAINER_KINDS = {
    list: NodeKind.LIST,
    tuple: NodeKind.TUPLE,
    set: NodeKind.SET,
    frozenset: NodeKind.FROZEN_SET,
}
"""
The kind of each container written as its items.
"""

TEXT_FORM_TYPES = (date, datetime, time, timedelta, timezone, Decimal, UUID, range)
"""
The classes whose instances are written as one text, besides paths and patterns.
"""

NAMED_TYPES = (
    type,
    types.FunctionType,
    types.BuiltinFunctionType,
    types.ModuleType,
    types.MethodType,
)
"""
The classes of the values written as a name.
"""

BUILT_IN_BASES = (str, int, float, bytes, list, tuple, dict, set, frozenset)
"""
The built-in classes a class may extend, whose value is then one of its fields.
"""

BASE_VALUE_FIELD = "(value)"
"""
The field holding the built-in value of an instance of a class extending a built-in one.
"""

# %% writing values


@dataclass(eq=False)
class Snapshotter:
    """
    Writes one value, up to a size.
    """

    remaining_nodes: int = 1500
    """
    How many more parts of the value are written before the rest is cut.
    """

    longest_text: int = 20000
    """
    How many characters of a text are kept.
    """

    greatest_depth: int = 12
    """
    How deeply nested a part may be.
    """

    enclosing: set[int] = field(default_factory=set)
    """
    The identities of the objects being written now.
    """

    def snapshot(self, value: Any, depth: int = 0) -> Any:
        """
        :param value: Any value.
        :param depth: How many values *value* is nested in.
        :return: The value as JSON data.
        """
        self.remaining_nodes -= 1
        if value is None or type(value) in (bool, int, float):
            return value
        if type(value) is str:
            return self.text(value)
        if isinstance(value, Enum):
            is_plain = type(value._value_) in (str, int)
            plain = {"VALUE": value._value_} if is_plain else {}
            return self.node(NodeKind.ENUM_MEMBER, value, TEXT=value._name_, **plain)
        if self.remaining_nodes < 0 or depth > self.greatest_depth:
            return {NodeKey.KIND: NodeKind.CUT}
        if id(value) in self.enclosing:
            return self.node(NodeKind.SEEN, value)
        self.enclosing.add(id(value))
        written = self.composite(value, depth + 1)
        self.enclosing.discard(id(value))
        return written

    def composite(self, value: Any, depth: int) -> Any:
        """
        :return: *value*, which is no plain JSON value, as JSON data.
        """
        kind = CONTAINER_KINDS.get(type(value))
        if kind is not None:
            return {NodeKey.KIND: kind, NodeKey.ITEMS: self.items(value, depth)}
        if type(value) is dict:
            return {
                NodeKey.KIND: NodeKind.DICTIONARY,
                NodeKey.ITEMS: [
                    [self.snapshot(key, depth), self.snapshot(item, depth)]
                    for key, item in list(value.items())
                ],
            }
        if type(value) is bytes:
            return {
                NodeKey.KIND: NodeKind.BYTES,
                NodeKey.TEXT: self.text(value.decode("latin-1")),
            }
        if isinstance(value, NAMED_TYPES):
            return {NodeKey.KIND: NodeKind.NAMED, NodeKey.TYPE: self.name_of(value)}
        if isinstance(value, PurePath):
            return self.node(NodeKind.TEXT_FORM, value, TEXT=PurePath.as_posix(value))
        if isinstance(value, re.Pattern):
            return self.node(
                NodeKind.TEXT_FORM, value, TEXT=f"{value.flags}:{value.pattern}"
            )
        if type(value) in TEXT_FORM_TYPES:
            return self.node(NodeKind.TEXT_FORM, value, TEXT=repr(value))
        fields = {name: self.snapshot(item, depth) for name, item in self.fields(value)}
        if not fields and not self.has_readable_fields(value):
            return self.node(NodeKind.OPAQUE, value)
        return self.node(NodeKind.OBJECT, value, FIELDS=fields)

    def items(self, value: Any, depth: int) -> list[Any]:
        """
        :return: The items of a container, those of a set in an order of their own.
        """
        items = [self.snapshot(item, depth) for item in list(value)]
        if isinstance(value, set | frozenset):
            items.sort(key=json.dumps)
        return items

    def text(self, text: str) -> Any:
        """
        :return: *text*, cut when it is long, with what tells it from other long ones.
        """
        if len(text) <= self.longest_text:
            return text
        encoded = text.encode("utf-8", "surrogatepass")
        return {
            NodeKey.KIND: NodeKind.LONG_TEXT,
            NodeKey.TEXT: text[: self.longest_text],
            NodeKey.LENGTH: len(text),
            NodeKey.DIGEST: hashlib.sha256(encoded).hexdigest(),
        }

    # %% the fields of an instance

    @classmethod
    def fields(cls, value: Any) -> Iterator[tuple[str, Any]]:
        """
        :return: The name and value of each field of an instance, leaving out what a
            cached property keeps there, which is no input but a result.
        """
        for base in BUILT_IN_BASES:
            if isinstance(value, base):
                yield BASE_VALUE_FIELD, base(value)
        if isinstance(value, BaseException):
            yield "args", value.args
        classes = type(value).__mro__
        cached = {
            name
            for owner in classes
            for name, attribute in vars(owner).items()
            if isinstance(attribute, cached_property)
        }
        if hasattr(value, "__dict__"):
            for name, item in list(vars(value).items()):
                if name not in cached and not str(name).startswith("__"):
                    yield str(name), item
        for owner in classes:
            for name, attribute in list(vars(owner).items()):
                if isinstance(attribute, types.MemberDescriptorType) and hasattr(
                    value, name
                ):
                    yield name, attribute.__get__(value)

    @classmethod
    def has_readable_fields(cls, value: Any) -> bool:
        """
        :return: Whether an instance without fields is known to have none.
        """
        return type(value).__module__ not in {"builtins", "_io", "_thread"} and hasattr(
            value, "__dict__"
        )

    # %% names

    @classmethod
    def node(cls, kind: NodeKind, value: Any, **parts: Any) -> dict[str, Any]:
        """
        :param parts: The node's further parts, by the names of :class:`NodeKey`.
        :return: The JSON object of an instance.
        """
        return {
            NodeKey.KIND: kind,
            NodeKey.TYPE: cls.name_of(type(value)),
            **{NodeKey[name]: part for name, part in parts.items()},
        }

    @staticmethod
    def name_of(value: Any) -> str:
        """
        :return: The module and qualified name of a class, function or module.
        """
        if isinstance(value, types.ModuleType):
            return f"{value.__name__}:"
        if isinstance(value, types.MethodType):
            value = value.__func__
        return f"{value.__module__}:{value.__qualname__}"


def is_node(value: Any, kind: NodeKind) -> bool:
    """
    :return: Whether JSON data stands for a value of that kind.
    """
    return isinstance(value, Mapping) and value.get(NodeKey.KIND) == kind
