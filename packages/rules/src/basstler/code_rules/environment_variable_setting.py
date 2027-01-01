"""
The shapes of code giving a variable of an environment its value.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass
from enum import StrEnum

from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern

# %% the patterns


class EnvironmentSettingPart(StrEnum):
    """
    The parts of a :class:`EnvironmentVariableSetting` its matcher saves by name.
    """

    VARIABLE = "variable"
    """
    The expression, or the keyword, naming the variable.
    """

    VALUE = "value"
    """
    The expression giving the value.
    """

    @property
    def matcher(self) -> matchers.SaveMatchedNode:
        """
        The matcher saving any node as this part.
        """
        return matchers.SaveMatchedNode(matchers.DoNotCare(), self)


@dataclass(frozen=True, kw_only=True)
class EnvironmentVariableSetting(CodePattern, ABC):
    """
    A shape of code giving a variable its value, whose matcher saves each
    :class:`EnvironmentSettingPart`; each subclass is one shape.

        >>> [
        ...     shape.__name__
        ...     for shape in EnvironmentVariableSetting.__subclasses__()
        ...     if shape.sources_in(source="{'PATH': a}")
        ... ]
        ['DictionaryEntry']
    """


@dataclass(frozen=True, kw_only=True)
class DictionaryEntry(EnvironmentVariableSetting):
    """
    An entry of a dictionary.

        >>> DictionaryEntry.sources_in(source="{**b, 'PATH': a}")
        ["'PATH': a"]
    """

    @classproperty
    def matcher(cls) -> matchers.DictElement:
        return matchers.DictElement(
            key=EnvironmentSettingPart.VARIABLE.matcher,
            value=EnvironmentSettingPart.VALUE.matcher,
        )


@dataclass(frozen=True, kw_only=True)
class KeywordArgument(EnvironmentVariableSetting):
    """
    An argument passed by keyword.

        >>> KeywordArgument.sources_in(source="dict(a, PATH=b)")
        ['PATH=b']
    """

    @classproperty
    def matcher(cls) -> matchers.Arg:
        return matchers.Arg(
            keyword=matchers.SaveMatchedNode(
                matchers.Name(), EnvironmentSettingPart.VARIABLE
            ),
            value=EnvironmentSettingPart.VALUE.matcher,
        )


@dataclass(frozen=True, kw_only=True)
class ItemAssignment(EnvironmentVariableSetting):
    """
    An assignment to one item.

        >>> ItemAssignment.sources_in(source="environ['PATH'] = a\\nenviron = b")
        ["environ['PATH'] = a"]
    """

    @classproperty
    def matcher(cls) -> matchers.Assign:
        item = matchers.SubscriptElement(
            matchers.Index(EnvironmentSettingPart.VARIABLE.matcher)
        )
        return matchers.Assign(
            targets=[matchers.AssignTarget(matchers.Subscript(slice=[item]))],
            value=EnvironmentSettingPart.VALUE.matcher,
        )


@dataclass(frozen=True, kw_only=True)
class SetenvCall(EnvironmentVariableSetting):
    """
    A call of a method named ``setenv``, as :meth:`pytest.MonkeyPatch.setenv` is.

        >>> SetenvCall.sources_in(source="patch.setenv('PATH', a); patch.delenv('PATH')")
        ["patch.setenv('PATH', a)"]
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return cls.matcher_of_variable(variable=EnvironmentSettingPart.VARIABLE.matcher)

    @classmethod
    def matcher_of_variable(
        cls, *, variable: matchers.OneOf | matchers.SaveMatchedNode
    ) -> matchers.Call:
        """
        :param variable: Matches the expression naming the variable.
        :return: The matcher of a call setting such a variable.
        """
        return matchers.Call(
            func=matchers.Attribute(attr=matchers.Name("setenv")),
            args=[
                matchers.Arg(variable),
                matchers.Arg(EnvironmentSettingPart.VALUE.matcher),
                matchers.ZeroOrMore(),
            ],
        )
