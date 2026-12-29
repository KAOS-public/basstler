"""
Tests for :mod:`basstler.code_rules.field_accessor_definition`: the accessors it
reports.
"""

from __future__ import annotations

import inspect
from pathlib import Path

from krrood.patterns import dataclass_field_descriptor

from basstler.code_rules.field_accessor_definition import (
    HandWrittenAccessor,
    HandWrittenFieldAccessorChecker,
)
from basstler_testing.constants.paths import FieldAccessorSnippet

from .marked_snippet import MarkedSnippet

# %% accessors written by hand


def test_a_data_descriptor_and_a_dataclass_property_setter_are_reported():
    """
    A setter of a computed property, or in a class that is no dataclass, may stay.
    """
    snippet = MarkedSnippet(path=FieldAccessorSnippet.HAND_WRITTEN_ACCESSORS)
    violations = list(HandWrittenFieldAccessorChecker().violations(path=snippet.path))

    assert [violation.first_line for violation in violations] == snippet.marked_lines
    assert [violation.description for violation in violations] == [
        HandWrittenAccessor.DATA_DESCRIPTOR,
        HandWrittenAccessor.DATACLASS_PROPERTY_SETTER,
    ]


def test_the_field_descriptor_base_may_define_its_own_setter():
    """
    The base class is the one place that implements ``__set__``.
    """
    base_module = Path(inspect.getsourcefile(dataclass_field_descriptor))

    assert list(HandWrittenFieldAccessorChecker().violations(path=base_module)) == []
