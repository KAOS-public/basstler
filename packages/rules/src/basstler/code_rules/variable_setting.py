"""
The shapes of code giving a variable of an environment its value.
"""

from __future__ import annotations

from abc import ABC
from enum import StrEnum

from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.patterns import CodePattern

# %% the patterns


class SettingPart(StrEnum):
    """
    The parts of a :class:`VariableSetting` its matcher saves by name.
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


class VariableSetting(CodePattern, ABC):
    """
    A shape of code giving a variable its value, whose matcher saves each
    :class:`SettingPart`; each subclass is one shape.
    """


class DictionaryEntry(VariableSetting):
    """
    An entry of a dictionary.

        >>> DictionaryEntry.sources_in(source="{**b, 'PATH': a}")
        ["'PATH': a"]
    """

    @classproperty
    def matcher(cls) -> matchers.DictElement:
        return matchers.DictElement(
            key=SettingPart.VARIABLE.matcher, value=SettingPart.VALUE.matcher
        )


class KeywordArgument(VariableSetting):
    """
    An argument passed by keyword.

        >>> KeywordArgument.sources_in(source="dict(a, PATH=b)")
        ['PATH=b']
    """

    @classproperty
    def matcher(cls) -> matchers.Arg:
        return matchers.Arg(
            keyword=matchers.SaveMatchedNode(matchers.Name(), SettingPart.VARIABLE),
            value=SettingPart.VALUE.matcher,
        )


class ItemAssignment(VariableSetting):
    """
    An assignment to one item.

        >>> ItemAssignment.sources_in(source="environ['PATH'] = a\\nenviron = b")
        ["environ['PATH'] = a"]
    """

    @classproperty
    def matcher(cls) -> matchers.Assign:
        item = matchers.SubscriptElement(matchers.Index(SettingPart.VARIABLE.matcher))
        return matchers.Assign(
            targets=[matchers.AssignTarget(matchers.Subscript(slice=[item]))],
            value=SettingPart.VALUE.matcher,
        )


class SetenvCall(VariableSetting):
    """
    A call of a method named ``setenv``, as :meth:`pytest.MonkeyPatch.setenv` is.

        >>> SetenvCall.sources_in(source="patch.setenv('PATH', a); patch.delenv('PATH')")
        ["patch.setenv('PATH', a)"]
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return matchers.Call(
            func=matchers.Attribute(attr=matchers.Name("setenv")),
            args=[
                matchers.Arg(SettingPart.VARIABLE.matcher),
                matchers.Arg(SettingPart.VALUE.matcher),
                matchers.ZeroOrMore(),
            ],
        )
