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
    A shape of code that gives a variable its value where its key names one, which the
    shape does not check; each subclass is one shape.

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
    An entry of a dictionary holding an environment.

        >>> EnvironmentVariableDictionaryEntry.sources_in(source="{**b, 'PATH': a}")
        ["'PATH': a"]
    """


@dataclass(frozen=True, kw_only=True)
class EnvironmentVariableKeywordArgument(KeywordArgument, EnvironmentVariableSetting):
    """
    An argument whose keyword is the variable.

        >>> EnvironmentVariableKeywordArgument.sources_in(source="dict(a, PATH=b)")
        ['PATH=b']
    """


@dataclass(frozen=True, kw_only=True)
class EnvironmentVariableItemAssignment(ItemAssignment, EnvironmentVariableSetting):
    """
    An assignment to one item of an environment.

        >>> EnvironmentVariableItemAssignment.sources_in(source="environ['PATH'] = a")
        ["environ['PATH'] = a"]
    """


@dataclass(frozen=True, kw_only=True)
class SetenvCall(EnvironmentVariableSetting):
    """
    An :class:`~basstler.code_modification.code_shapes.AttributeCall` of ``setenv``, as
    a call of :meth:`pytest.MonkeyPatch.setenv` is.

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
