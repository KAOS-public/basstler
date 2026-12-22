"""
Tests for the questions answered over the catalogue of a commit.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest

from basstler.code_catalogue.catalogue import CommitCatalogue
from basstler.code_catalogue.comparison import CatalogueComparison, UnmatchedReason
from basstler.code_catalogue.references import UnknownReason
from basstler.code_questions.answer import Answer, UndecidedReason
from basstler.code_questions.exceptions import NameInSeveralFiles, NameNotInCatalogue
from basstler.code_questions.questions import (
    BodyChangeQuestion,
    FieldTypeQuestion,
    NameQuestion,
    SignatureTypeQuestion,
    SubclassQuestion,
)

from basstler_testing.code_catalogue_sample import SampleCommits
from basstler_testing.constants.paths import CodeCatalogueSample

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


# %% what an answer cannot hold


@pytest.fixture(scope="module")
def questioned(tmp_path_factory: pytest.TempPathFactory) -> CommitCatalogue:
    """
    :return: The catalogue of a project whose source leaves much of an answer open.
    """
    return SampleCommits.catalogue_of(
        tmp_path_factory.mktemp("questioned"), CodeCatalogueSample.QUESTIONED
    )


def undecided_in(answer: Answer) -> list[tuple[str, str]]:
    """
    :param answer: An answer.
    :return: The name of each definition undecided, with the reason.
    """
    return [(one.definition.name, one.reason) for one in answer.undecided]


def test_what_inherits_from_an_undecided_class_or_an_alias_is_undecided(
    questioned: CommitCatalogue,
):
    """
    At any depth, unless another base makes it a subclass the source shows.
    """
    answer = SubclassQuestion(questioned, "shapes.Shape").answer()
    assert [name for name, _ in names(answer)] == [
        "shapes.Square",
        "shapes.ThroughBoth",
    ]
    assert undecided_in(answer) == [
        ("Computed", UnknownReason.NOT_A_NAME),
        ("ThroughComputed", UndecidedReason.UNDECIDED_BASE),
        ("ThroughAlias", UndecidedReason.ALIAS),
        ("FarThroughAlias", UndecidedReason.UNDECIDED_BASE),
    ]


def test_a_class_outside_the_commit_may_be_inherited_through_another_outside_it(
    questioned: CommitCatalogue,
):
    """
    What such a base inherits from is not read; :class:`object` inherits from nothing.
    """
    answer = SubclassQuestion(questioned, "enum.IntEnum").answer()
    assert names(answer) == [("shapes.Number", "IntEnum")]
    assert ("Text", UndecidedReason.BASE_OUTSIDE_COMMIT) in undecided_in(answer)
    assert "Plain" not in dict(undecided_in(answer))


@pytest.mark.parametrize(
    "question", [SubclassQuestion, FieldTypeQuestion, SignatureTypeQuestion]
)
def test_every_answer_about_a_commit_names_the_files_that_cannot_be_read(
    questioned: CommitCatalogue, question: type[NameQuestion]
):
    """
    A subclass in such a file is missing from the answer, which says so.
    """
    unreadable = PurePosixPath("unparsable.py")
    answer = question(questioned, "shapes.Shape").answer()
    assert answer.unreadable_files == (unreadable,)
    assert f"  {unreadable}" in list(answer.lines)


def test_a_name_that_may_be_in_an_unreadable_file_is_refused_with_that_file(
    questioned: CommitCatalogue,
):
    """
    The commit may define it after all.
    """
    with pytest.raises(NameNotInCatalogue) as raised:
        SubclassQuestion(questioned, "unparsable.Hidden").answer()
    assert raised.value.unreadable_files == (PurePosixPath("unparsable.py"),)


def test_a_body_in_a_file_only_one_commit_holds_readable_is_undecided(tmp_path: Path):
    """
    The definition may have another body or be gone, so it is not left out.
    """
    git = SampleCommits.empty_repository(tmp_path)
    files = SampleCommits.snippets_in(CodeCatalogueSample.QUESTIONED)
    base = git.commit_files(None, {"module.py": files["first/report.py"]}, "Base")
    head = git.commit_files(base, {"module.py": files["unparsable.py"]}, "Head")
    answer = BodyChangeQuestion(CatalogueComparison.between(git, base, head)).answer()
    assert answer.findings == ()
    assert undecided_in(answer) == [
        (name, UnmatchedReason.UNREADABLE_FILE)
        for name in ("module", "Base", "First", "make")
    ]
    assert answer.unreadable_files == (PurePosixPath("module.py"),)


# %% two files of one name


@pytest.mark.parametrize(
    ("question", "part"),
    [
        (SubclassQuestion, ("report.First", "Base")),
        (FieldTypeQuestion, ("report.First", "held: Base")),
        (SignatureTypeQuestion, ("report.make", "base: Base")),
    ],
)
def test_a_name_two_files_define_is_asked_about_in_one_of_them(
    questioned: CommitCatalogue,
    question: type[NameQuestion],
    part: tuple[str, str],
):
    """
    Without a file the question is refused; with one, only what refers to that file's
    definition is found.
    """
    files = (PurePosixPath("first/report.py"), PurePosixPath("second/report.py"))
    with pytest.raises(NameInSeveralFiles) as raised:
        question(questioned, "report.Base").answer()
    assert raised.value.files == files
    answer = question(questioned, "report.Base", files[0]).answer()
    assert names(answer) == [part]
    assert {finding.definition.file for finding in answer.findings} == {files[0]}
