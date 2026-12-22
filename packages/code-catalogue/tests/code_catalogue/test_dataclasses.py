"""
Tests for what the catalogue says of a dataclass, against what Python makes of it.
"""

from __future__ import annotations

import dataclasses
import sys
from pathlib import PurePosixPath
from types import ModuleType

import pytest

from basstler.code_catalogue.definitions import (
    ClassDefinition,
    DataclassFieldOptions,
    DataclassOptions,
    StaticTruth,
)
from basstler.code_catalogue.reader import DefinitionReader
from basstler.text_file import TextFile

from basstler_testing.constants.paths import CodeCatalogueSample

YES, NO, UNKNOWN = StaticTruth.YES, StaticTruth.NO, StaticTruth.UNKNOWN


def classes_in(sample: CodeCatalogueSample) -> dict[str, ClassDefinition]:
    """
    :param sample: A Python file.
    :return: Its classes, by name.
    """
    return {
        one.name: one
        for one in DefinitionReader.for_file_alone(
            TextFile(sample).read(), PurePosixPath("module.py")
        ).definitions()
        if isinstance(one, ClassDefinition)
    }


def fields_of(definition: ClassDefinition) -> dict[str, DataclassFieldOptions]:
    """
    :param definition: A class.
    :return: How its initializer takes each of its fields, by name.
    """
    return {
        attribute.name: attribute.dataclass_field
        for attribute in definition.attributes
        if attribute.dataclass_field is not None
    }


# %% which names are fields


@pytest.mark.parametrize(
    "sample",
    [CodeCatalogueSample.DATACLASSES, CodeCatalogueSample.DATACLASSES_KEPT_AS_TEXT],
)
def test_the_fields_are_those_python_finds(
    sample: CodeCatalogueSample, monkeypatch: pytest.MonkeyPatch
):
    """
    A class variable and the marker of keyword-only fields are read as
    :mod:`dataclasses` reads them, from whichever module, quoted or not.
    """
    pytest.importorskip("typing_extensions")
    text = TextFile(sample).read().partition("\n\nDEFAULT = ")[0]
    module = ModuleType("module")
    monkeypatch.setitem(sys.modules, module.__name__, module)
    exec(compile(text, sample.name, "exec", dont_inherit=True), vars(module))
    classes = classes_in(sample)
    for name in ("ClassVariables", "Marked", "QuotedMarker", "ModuleMarker"):
        assert fields_of(classes[name]) == {
            field.name: DataclassFieldOptions(YES, YES if field.kw_only else NO)
            for field in dataclasses.fields(vars(module)[name])
        }


def test_a_default_that_may_configure_the_field_leaves_it_unknown():
    """
    A literal, a constant and a builtin's instance are defaults; what a function
    returns, or a later assignment, may take the field out of the initializer.
    """
    taken = DataclassFieldOptions(YES, NO)
    unknown = DataclassFieldOptions(UNKNOWN, UNKNOWN)
    left_out = DataclassFieldOptions(NO, NO)
    assert fields_of(classes_in(CodeCatalogueSample.DATACLASSES)["Defaults"]) == {
        "literal": taken,
        "constant": taken,
        "builtin": taken,
        "configured": left_out,
        "called": unknown,
        "named": unknown,
        "assigned_later": left_out,
        "assigned_twice": unknown,
    }


# %% the decorator


def test_a_decorator_that_may_be_the_dataclass_one_is_told_from_none():
    """
    An alias is followed; what a call returns is unknown, and then so is what the
    decorator is passed.
    """
    classes = classes_in(CodeCatalogueSample.DATACLASSES)
    assert {
        name: (classes[name].has_dataclass_decorator, classes[name].dataclass_options)
        for name in ("ByAlias", "ByComputedDecorator", "ByOtherFunction", "Undecorated")
    } == {
        "ByAlias": (YES, DataclassOptions(YES, NO, YES)),
        "ByComputedDecorator": (UNKNOWN, None),
        "ByOtherFunction": (NO, None),
        "Undecorated": (NO, None),
    }


def test_the_decorator_writes_no_initializer_where_the_class_defines_one():
    """
    One defined in a block that may not run leaves it unknown.
    """
    classes = classes_in(CodeCatalogueSample.DATACLASSES)
    assert {
        name: options.generates_initializer
        for name in (
            "Defaults",
            "OwnInitializer",
            "ConditionalInitializer",
            "WithoutInitializer",
        )
        if (options := classes[name].dataclass_options)
    } == {
        "Defaults": YES,
        "OwnInitializer": NO,
        "ConditionalInitializer": UNKNOWN,
        "WithoutInitializer": NO,
    }


# %% strings within an annotation


def test_a_string_within_an_annotation_is_a_type_only_where_it_is_read_as_one():
    """
    The value ``Literal`` lists is none, from whichever module; within something unknown
    it may be either.
    """
    literals = classes_in(CodeCatalogueSample.DATACLASSES)["Literals"]
    assert {
        attribute.name: [
            reference.definition for reference in attribute.declared_type.references
        ]
        for attribute in literals.attributes
    } == {
        "value": ["typing_extensions.Literal"],
        "renamed": ["typing.Literal"],
        "outside": ["name not bound", "text of unknown use"],
        "container": ["builtins.list", "builtins.int"],
    }
