"""
Tests for the questions answered over the catalogue of a commit.
"""

from __future__ import annotations

import pytest

from basstler.code_catalogue.comparison import CatalogueComparison
from basstler.code_catalogue.references import UnknownReason
from basstler.code_questions.answer import Answer
from basstler.code_questions.exceptions import NameNotInCatalogue
from basstler.code_questions.questions import (
    BodyChangeQuestion,
    FieldTypeQuestion,
    SignatureTypeQuestion,
    SubclassQuestion,
)

from basstler_testing.code_catalogue_sample import SampleCommits

SHAPE = "shapes.areas.Shape"
"""
The abstract class of the sample project.
"""

CORNER = "shapes.areas.Corner"
"""
The class a figure is made of.
"""


@pytest.fixture(scope="module")
def comparison(tmp_path_factory: pytest.TempPathFactory) -> CatalogueComparison:
    """
    :return: The sample project's two versions, compared.
    """
    commits = SampleCommits.create(tmp_path_factory.mktemp("sample-project"))
    return CatalogueComparison.between(commits.git, commits.base, commits.head)


def names(answer: Answer) -> list[tuple[str, str | None]]:
    """
    :param answer: An answer.
    :return: The qualified name of each definition found, with the part that matched.
    """
    return [
        (finding.definition.qualified_name, finding.part) for finding in answer.findings
    ]


# %% the questions


def test_subclasses_are_found_at_any_depth(comparison: CatalogueComparison):
    """
    A class inheriting through another, and one in a file outside every import root,
    are found with the base they name.
    """
    assert names(SubclassQuestion(comparison.base, SHAPE).answer()) == [
        ("shapes.areas.Polygon", "Shape"),
        ("shapes.areas.Square", "Polygon"),
        ("report.Titled", "shapes.Shape"),
    ]


def test_a_class_with_an_unknown_base_may_be_a_subclass(
    comparison: CatalogueComparison,
):
    """
    It is no subclass the source shows, so it is listed as undecided with the reason.
    """
    answer = SubclassQuestion(comparison.base, CORNER).answer()
    assert answer.findings == ()
    assert [
        (undecided.definition.qualified_name, undecided.reason)
        for undecided in answer.undecided
    ] == [("report.Titled", UnknownReason.NOT_A_NAME)]


def test_classes_holding_a_field_of_a_type_are_found_inside_a_container_too(
    comparison: CatalogueComparison,
):
    """
    A field annotated with a mapping to the type holds it.
    """
    assert names(
        FieldTypeQuestion(comparison.base, "shapes.areas.Polygon").answer()
    ) == [
        ("shapes.areas.Polygon", "known: ClassVar[dict[str, Polygon]]"),
    ]


def test_functions_taking_or_returning_a_type_are_found(
    comparison: CatalogueComparison,
):
    """
    Each is listed once per parameter or result of the type.
    """
    assert names(SignatureTypeQuestion(comparison.base, CORNER).answer()) == [
        ("shapes.areas.Shape.grown", "about: Corner | None"),
        ("shapes.areas.identity", "value: Corner"),
        ("shapes.areas.identity", "returns Corner"),
    ]


def test_values_without_an_annotation_are_counted(comparison: CatalogueComparison):
    """
    They may hold any type, so the answer says how many there are.
    """
    unannotated_parameters_and_results = [
        declared_type
        for definition in comparison.base.definitions
        if definition.kind in ("function", "method")
        for declared_type in definition.declared_types
        if declared_type.text is None
    ]
    assert SignatureTypeQuestion(comparison.base, CORNER).answer().unannotated == len(
        unannotated_parameters_and_results
    )


def test_definitions_that_changed_body_leave_out_those_changed_otherwise(
    comparison: CatalogueComparison,
):
    """
    A changed signature or documentation is no changed body.
    """
    assert names(BodyChangeQuestion(comparison).answer()) == [
        ("shapes.areas.Polygon", None),
        ("shapes.areas.Polygon.area", None),
    ]


# %% names


def test_a_name_nothing_defines_or_refers_to_is_refused(
    comparison: CatalogueComparison,
):
    """
    An empty answer would read as though the class had no subclass; the names ending
    like it are suggested.
    """
    with pytest.raises(NameNotInCatalogue) as raised:
        SubclassQuestion(comparison.base, "Shape").answer()
    assert raised.value.similar_names == (SHAPE,)


def test_a_type_the_commit_only_imports_can_be_asked_for(
    comparison: CatalogueComparison,
):
    """
    It is named by the path it is imported by.
    """
    assert names(SubclassQuestion(comparison.base, "enum.StrEnum").answer()) == [
        ("shapes.colours.Colour", "StrEnum")
    ]
