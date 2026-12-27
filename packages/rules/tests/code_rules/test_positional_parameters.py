"""
Tests for :mod:`basstler.code_rules.positional_parameters`: the dataclasses and methods
it reports.
"""

from __future__ import annotations

from basstler.code_rules.positional_parameters import (
    PositionalFieldsChecker,
    PositionalParametersChecker,
    SourceClasses,
)
from basstler_testing.constants.paths import (
    EnumMixinSnippet,
    PositionalParametersSnippet,
)

from .marked_snippet import MarkedSnippet

# %% dataclasses


def test_dataclasses_taking_fields_positionally_are_reported():
    """
    Whether the decorator is imported or reached through :mod:`dataclasses`; a dataclass
    an enum mixes in is not reported.
    """
    snippet = MarkedSnippet(path=PositionalParametersSnippet.POSITIONAL_DEFINITIONS)

    assert snippet.reported_code(checker=PositionalFieldsChecker()) == [
        "@dataclass  # violation",
        "@dataclasses.dataclass(frozen=True)  # violation",
    ]


def test_a_dataclass_of_an_unimportable_module_is_reported():
    """
    Its module cannot be asked whether an enum mixes it in.
    """
    snippet = MarkedSnippet(path=PositionalParametersSnippet.UNIMPORTABLE_DEFINITIONS)

    assert snippet.reported_code(checker=PositionalFieldsChecker()) == [
        "@dataclass  # violation"
    ]


def test_a_dataclass_an_enum_of_another_module_mixes_in_is_not_reported():
    """
    The enum is found although nothing imported its module; the other dataclass its
    module names is reported.
    """
    snippet = MarkedSnippet(path=EnumMixinSnippet.DATACLASSES)

    assert snippet.reported_lines(checker=PositionalFieldsChecker()) == (
        snippet.marked_lines
    )


def test_a_script_that_exits_on_import_does_not_end_the_check():
    """
    An exit is no :class:`Exception`, and would end the check as if it had passed.
    """
    snippet = MarkedSnippet(path=PositionalParametersSnippet.EXITING_SCRIPT)

    assert snippet.reported_lines(checker=PositionalFieldsChecker()) == (
        snippet.marked_lines
    )


# %% methods


def test_methods_taking_parameters_positionally_are_reported():
    """
    Static methods and overrides of the repository's own methods too, over every line of
    their parameters; not those Python, a library or a marked method's caller calls.
    """
    snippet = MarkedSnippet(path=PositionalParametersSnippet.POSITIONAL_DEFINITIONS)

    assert snippet.reported_code(checker=PositionalParametersChecker()) == [
        "def positional(self, value: int) -> int:  # violation",
        "def positional_static(value: int) -> int:  # violation",
        "def positional_over_several_lines(  # violation\n        self,\n"
        "        value: int,",
        "def positional(self, value: int) -> int:  # violation",
        "def positional(self, value: int) -> int:  # violation",
    ]


def test_in_an_unimportable_module_a_method_of_a_class_with_bases_is_left_out():
    """
    It might override a method an installed base class calls positionally.
    """
    snippet = MarkedSnippet(path=PositionalParametersSnippet.UNIMPORTABLE_DEFINITIONS)
    _, method_without_bases = snippet.marked_lines

    assert snippet.reported_lines(checker=PositionalParametersChecker()) == [
        method_without_bases
    ]


# %% the classes of a file


def test_a_class_is_scoped_by_the_name_python_qualifies_it_with():
    """
    A class inside a function too, so it is never taken for one at module level.
    """
    scopes = {
        definition.node.name: ".".join(definition.scope)
        for definition in SourceClasses(
            path=PositionalParametersSnippet.NESTED_CLASSES
        ).definitions()
    }

    assert scopes == {
        "Outer": "Outer",
        "Inner": "Outer.Inner",
        "Local": "build.<locals>.Local",
    }
