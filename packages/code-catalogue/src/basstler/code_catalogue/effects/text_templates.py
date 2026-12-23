"""
Which special methods a text template runs on the values filled into it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from itertools import count
from types import MappingProxyType
from typing import Self

from basstler.regular_expression import (
    CharacterClass,
    CharacterSet,
    RegularExpression,
    Wildcard,
)

# %% what a conversion runs

WRITTEN = ("__str__", "__repr__")
"""
What writing an object as :class:`str` does runs, each instead of those after it.
"""

REPRESENTED = ("__repr__",)
"""
What writing an object as :func:`repr` does runs.
"""

FORMATTED = ("__format__", "__str__", "__repr__")
"""
What writing an object as :func:`format` does runs, each instead of those after it.
"""

CONVERSIONS = MappingProxyType({"s": WRITTEN, "r": REPRESENTED, "a": REPRESENTED})
"""
What each conversion written behind ``!`` runs.
"""

WHOLE_NUMBER = ("__int__", "__index__", "__trunc__")
"""
What a conversion to a whole number runs, each instead of those after it.
"""

DECIMAL_NUMBER = ("__float__", "__index__")
"""
What a conversion to a number with a decimal point runs, each instead of those after it.
"""

PERCENT_CONVERSIONS = MappingProxyType(
    dict(CONVERSIONS)
    | dict.fromkeys("diu", WHOLE_NUMBER)
    | dict.fromkeys("oxXc", ("__index__",))
    | dict.fromkeys("eEfFgG", DECIMAL_NUMBER)
    | {"b": ("__bytes__",)}
)
"""
What each letter ending a ``%`` field runs.
"""


# %% fields


class FieldPart(StrEnum):
    """
    The parts of a template's field that decide what filling it runs.
    """

    ARGUMENT = "argument"
    """
    The position or name of the value.
    """

    LOOKUP = "lookup"
    """
    The attributes and items leading from it to what is written.
    """

    CONVERSION = "conversion"
    """
    The letter saying how it is written.
    """


PERCENT_FIELD = RegularExpression.sequence(
    "%",
    RegularExpression.sequence(
        "(",
        CharacterSet.any_except(")").zero_or_more().captured_as(FieldPart.ARGUMENT),
        ")",
    ).optional(),
    CharacterSet.any_of(CharacterClass.DIGIT, "#+-. *hlL").zero_or_more(),
    RegularExpression.sequence(Wildcard.ANY_CHARACTER).captured_as(
        FieldPart.CONVERSION
    ),
).compiled()
"""
One place a ``%`` template fills.
"""

FORMAT_FIELD = RegularExpression.either(
    "{{",
    RegularExpression.sequence(
        "{",
        CharacterSet.any_except("{}!:.[")
        .zero_or_more()
        .captured_as(FieldPart.ARGUMENT),
        CharacterSet.any_except("{}!:").zero_or_more().captured_as(FieldPart.LOOKUP),
        RegularExpression.sequence(
            "!",
            RegularExpression.sequence(Wildcard.ANY_CHARACTER).captured_as(
                FieldPart.CONVERSION
            ),
        ).optional(),
    ),
).compiled()
"""
One place a template of :meth:`str.format` fills, or an escaped brace.
"""


@dataclass(frozen=True)
class TemplateField:
    """
    One place a template fills.
    """

    argument: str
    """
    The position or name of the value filled in.
    """

    methods: tuple[str, ...]
    """
    The special method run on the value, then those run instead when its class does not
    have it.
    """

    has_lookup: bool = False
    """
    Whether attributes or items of the argument are written instead of it.
    """

    @classmethod
    def in_percent_template(cls, template: str) -> tuple[Self, ...]:
        """
        :param template: The left operand of a ``%``.
        :return: Each value it fills in.
        """
        found: list[Self] = []
        for match in PERCENT_FIELD.finditer(template):
            methods = PERCENT_CONVERSIONS.get(match[FieldPart.CONVERSION])
            if methods is not None:
                key = match[FieldPart.ARGUMENT]
                found.append(cls(str(len(found)) if key is None else key, methods))
        return tuple(found)

    @classmethod
    def in_format_template(cls, template: str) -> tuple[Self, ...]:
        """
        :param template: A template of :meth:`str.format`.
        :return: Each value it fills in.
        """
        positions = count()
        return tuple(
            cls(
                match[FieldPart.ARGUMENT] or str(next(positions)),
                CONVERSIONS.get(match[FieldPart.CONVERSION], FORMATTED),
                bool(match[FieldPart.LOOKUP]),
            )
            for match in FORMAT_FIELD.finditer(template)
            if match[FieldPart.ARGUMENT] is not None
        )
