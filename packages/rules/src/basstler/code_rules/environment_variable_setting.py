"""
The shapes of code giving a variable of an environment its value.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass

from libcst import matchers

from basstler.class_property import classproperty
from basstler.code_modification.code_shapes import (
    AttributeCall,
    DictionaryEntry,
    ExpressionMatcher,
    ItemAssignment,
    KeyedValue,
    KeyedValuePart,
    KeywordArgument,
)

# %% the patterns


@dataclass(frozen=True, kw_only=True)
class EnvironmentVariableSetting(KeyedValue, ABC):
    """
    A shape of code that can set an environment variable; whether its key names one is
    not checked. Each subclass is one shape.

        >>> [
        ...     shape.__name__
        ...     for shape in EnvironmentVariableSetting.__subclasses__()
        ...     if shape.sources_in(source="{'PATH': a}")
        ... ]
        ['EnvironmentVariableDictionaryEntry']
    """


@dataclass(frozen=True, kw_only=True)
class EnvironmentVariableDictionaryEntry(DictionaryEntry, EnvironmentVariableSetting):
    """
    An entry of a dictionary, which can set a variable in an environment.

        >>> EnvironmentVariableDictionaryEntry.sources_in(source="{**b, 'PATH': a}")
        ["'PATH': a"]
    """


@dataclass(frozen=True, kw_only=True)
class EnvironmentVariableKeywordArgument(KeywordArgument, EnvironmentVariableSetting):
    """
    An argument passed by keyword, which can set the variable its keyword names.

        >>> EnvironmentVariableKeywordArgument.sources_in(source="dict(a, PATH=b)")
        ['PATH=b']
    """


@dataclass(frozen=True, kw_only=True)
class EnvironmentVariableItemAssignment(ItemAssignment, EnvironmentVariableSetting):
    """
    An assignment to one item, which can set a variable in an environment.

        >>> EnvironmentVariableItemAssignment.sources_in(source="environ['PATH'] = a")
        ["environ['PATH'] = a"]
    """


@dataclass(frozen=True, kw_only=True)
class SetenvCall(EnvironmentVariableSetting):
    """
    A call of an attribute named ``setenv``, as of :meth:`pytest.MonkeyPatch.setenv`,
    whose matcher :class:`~basstler.code_modification.code_shapes.AttributeCall` builds.

        >>> SetenvCall.sources_in(source="patch.setenv('PATH', a); patch.delenv('PATH')")
        ["patch.setenv('PATH', a)"]
    """

    @classproperty
    def matcher(cls) -> matchers.Call:
        return cls.matcher_of_variable(variable=KeyedValuePart.KEY.matcher)

    @classmethod
    def matcher_of_variable(cls, *, variable: ExpressionMatcher) -> matchers.Call:
        """
        :param variable: Matches the expression naming the variable.
        :return: The matcher of a call setting such a variable.
        """
        return AttributeCall.matcher_of_attribute(
            attribute_name="setenv",
            first_arguments=[variable, KeyedValuePart.VALUE.matcher],
        )
