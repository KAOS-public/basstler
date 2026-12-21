"""
Tests for looking the definitions of a commit up by name and by inheritance.
"""

from __future__ import annotations

import pytest

from basstler.review_triage.definitions import DefinitionIndex, SourceDefinitions
from basstler.text_file import TextFile

from basstler_testing.constants.paths import CodeCatalogueSample


@pytest.fixture
def index() -> DefinitionIndex:
    """
    :return: The definitions of the sample project's module of figures.
    """
    figures = CodeCatalogueSample.BASE_TREE / "src" / "shapes" / "areas.py"
    return DefinitionIndex(SourceDefinitions((TextFile(figures).read(),)))


def test_a_name_finds_every_function_method_and_class_defined_by_it(
    index: DefinitionIndex,
):
    """
    Two classes define a method of one name; a module's value of a name is none of them.
    """
    assert [one.owner for one in index.definitions_of("area")] == [
        one.qualified_name
        for name in ("Shape", "Polygon")
        for one in index.classes_named(name)
    ]
    assert index.definitions_of("Corners") == ()


def test_subclasses_are_found_at_any_depth(index: DefinitionIndex):
    """
    A class inheriting through another is a subclass of the first.
    """
    assert [one.name for one in index.subclasses_of("Shape")] == ["Polygon", "Square"]


def test_ancestors_are_the_classes_the_commit_defines(index: DefinitionIndex):
    """
    A base no file defines is not among them.
    """
    square = index.classes_named("Square")
    assert [one.name for one in index.ancestors_of(list(square))] == [
        "Polygon",
        "Shape",
    ]


@pytest.mark.parametrize(
    ("name", "is_identity"), [("identity", True), ("largest", False), ("none", False)]
)
def test_an_identity_only_returns_its_argument(
    index: DefinitionIndex, name: str, is_identity: bool
):
    """
    A name nothing defines is not known to be one.
    """
    assert index.is_identity(name) is is_identity
