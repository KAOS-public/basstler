"""
The general shapes of code that more particular patterns build on.
"""

from __future__ import annotations

from abc import ABC
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern

type ExpressionMatcher = (
    matchers.BaseMatcherNode | matchers.MatchMetadataIfTrue | matchers.DoNotCareSentinel
)
"""
What an expression in a shape is matched by.
"""

# %% values given to a key


class KeyedValuePart(StrEnum):
    """
    The parts of a :class:`KeyedValue` its matcher saves by name.
    """

    KEY = "key"
    """
    The expression, or the keyword, the value is given to.
    """

    VALUE = "value"
    """
    The expression giving the value.
    """

    @property
    def matcher(self) -> ExpressionMatcher:
        """
        The matcher saving any node as this part.
        """
        return matchers.SaveMatchedNode(matchers.DoNotCare(), self)


@dataclass(frozen=True, kw_only=True)
class KeyedValue(CodePattern, ABC):
    """
    A shape of code giving a value to a key, whose matcher saves each
    :class:`KeyedValuePart`.

        >>> [
        ...     shape.__name__
        ...     for shape in (DictionaryEntry, KeywordArgument, ItemAssignment)
        ...     if shape.sources_in(source="{'colour': a}")
        ... ]
        ['DictionaryEntry']
    """


@dataclass(frozen=True, kw_only=True)
class DictionaryEntry(KeyedValue):
    """
    An entry of a dictionary.

        >>> DictionaryEntry.sources_in(source="{**b, 'colour': a}")
        ["'colour': a"]
    """

    @classproperty
    def matcher(cls) -> matchers.DictElement:
        return matchers.DictElement(
            key=KeyedValuePart.KEY.matcher, value=KeyedValuePart.VALUE.matcher
        )


@dataclass(frozen=True, kw_only=True)
class KeywordArgument(KeyedValue):
    """
    An argument passed by keyword.

        >>> KeywordArgument.sources_in(source="paint(a, colour=b)")
        ['colour=b']
    """

    @classproperty
    def matcher(cls) -> matchers.Arg:
        return matchers.Arg(
            keyword=matchers.SaveMatchedNode(matchers.Name(), KeyedValuePart.KEY),
            value=KeyedValuePart.VALUE.matcher,
        )


@dataclass(frozen=True, kw_only=True)
class ItemAssignment(KeyedValue):
    """
    An assignment to one item and nothing else; a starred index counts as an item.

        >>> ItemAssignment.sources_in(source="a['colour'] = b\\na = b\\na[0] = c = b")
        ["a['colour'] = b"]
    """

    @classproperty
    def matcher(cls) -> matchers.Assign:
        return matchers.Assign(
            targets=[
                cls.matcher_of_target(
                    key=KeyedValuePart.KEY.matcher, container=matchers.DoNotCare()
                )
            ],
            value=KeyedValuePart.VALUE.matcher,
        )

    @classmethod
    def matcher_of_target(
        cls, *, key: ExpressionMatcher, container: ExpressionMatcher
    ) -> matchers.AssignTarget:
        """
        :param key: Matches the key of the item.
        :param container: Matches the expression holding the item.
        :return: The matcher of such an item as the target of an assignment.
        """
        item = matchers.SubscriptElement(matchers.Index(key))
        return matchers.AssignTarget(matchers.Subscript(value=container, slice=[item]))


# %% calls


@dataclass(frozen=True, kw_only=True)
class AttributeCall(CodePattern):
    """
    A call of an attribute, as a call of a method is.

        >>> AttributeCall.sources_in(source="wall.paint(a); paint(a)")
        ['wall.paint(a)']
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(func=matchers.Attribute())

    @classmethod
    def matcher_of_attribute(
        cls,
        *,
        attribute_name: str,
        first_arguments: Sequence[ExpressionMatcher],
    ) -> matchers.Call:
        """
        :param first_arguments: Match the values of the first arguments, in order,
            whether passed by position, by keyword or starred.
        :return: The matcher of a call of *attribute_name* with such arguments, whatever
            follows them.
        """
        return matchers.Call(
            func=matchers.Attribute(attr=matchers.Name(attribute_name)),
            args=[*map(matchers.Arg, first_arguments), matchers.ZeroOrMore()],
        )
