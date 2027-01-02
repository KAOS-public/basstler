"""
Tests for searching the Python modules of one commit for the classes inheriting from a
class.
"""

from __future__ import annotations

from enum import StrEnum

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.git.commit_tree import CommitTree
from basstler.git.revision import UnresolvedRevision
from basstler.review_triage.commit_tree import CommitModules
from basstler.review_triage.call_targets import (
    ClassTarget,
    MethodTarget,
    ReachableDefinition,
)
from basstler.review_triage.definitions import DefinitionIndex
from basstler.review_triage.property_calls import (
    PropertyCall,
    UnprovenPropertyCall,
    UnprovenReplacement,
)
from basstler.review_triage.renames import RenameMap
from basstler.review_triage.signatures import SignatureReader
from basstler.review_triage.tree_matching import ProofEvidence

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.scratch_repository import ScratchRepository
from basstler.text_file import TextFile


class ShapeClass(StrEnum):
    """
    The classes of the class header dataset.
    """

    SHAPE = "Shape"
    """
    The class whose subclasses are looked for.
    """

    CIRCLE = "Circle"
    """
    A subclass naming it on the line defining the class.
    """

    SQUARE = "Square"
    """
    A subclass naming it on a line after the one defining the class.
    """

    TRIANGLE = "Triangle"
    """
    A subclass defined in a module a merge left conflicted.
    """


# %% fixtures


def committed_class_headers(
    repository: ScratchRepository, modules: dict[str, str]
) -> CommitModules:
    """
    :param repository: The repository to commit in.
    :param modules: Further modules to commit, by file name.
    :return: The modules of a commit holding the class header dataset and those
        modules.
    """
    for module in DatasetLocation.CLASS_HEADERS.iterdir():
        repository.write(
            relative_path=module.name, content=TextFile(path=module).read()
        )
    for name, text in modules.items():
        repository.write(relative_path=name, content=text)
    repository.commit_everything(message="Add the classes")
    git = repository.git
    return CommitModules(
        tree=CommitTree(git=git, commit=git.commit_at(revision=UnresolvedRevision.head))
    )


@pytest.fixture
def class_headers(scratch_repository: ScratchRepository) -> CommitModules:
    """
    :return: The modules of a commit holding the class header dataset.
    """
    return committed_class_headers(scratch_repository, {})


@pytest.fixture
def conflicted_class_headers(scratch_repository: ScratchRepository) -> CommitModules:
    """
    :return: The modules of a commit holding the class header dataset and a subclass a
        merge left conflicted.
    """
    return committed_class_headers(
        scratch_repository,
        {
            DatasetLocation.CONFLICTED_MODULE.stem: TextFile(
                path=DatasetLocation.CONFLICTED_MODULE
            ).read()
        },
    )


# %% the classes inheriting from a class


def test_the_files_subclassing_a_class_are_those_naming_it_among_their_bases(
    class_headers: CommitModules,
):
    """
    A file naming the class among the bases of one of its classes is found, whether on
    the line defining the class or after it; a file only mentioning the class is not.
    """
    commit = class_headers.tree.commit

    found = class_headers.files_subclassing(name=ShapeClass.SHAPE)

    assert set(found) == {f"{commit}:circle.py", f"{commit}:square.py"}


def test_every_subclass_of_a_commit_is_found(class_headers: CommitModules):
    """
    The classes of a commit inheriting from a class are found wherever their bases are
    written.
    """
    found = DefinitionIndex(search=class_headers).subclasses_of(name=ShapeClass.SHAPE)

    assert {definition.name for definition in found} == {
        ShapeClass.CIRCLE,
        ShapeClass.SQUARE,
    }


# %% a module that does not parse


def test_a_class_a_module_that_does_not_parse_defines_has_no_known_definition(
    conflicted_class_headers: CommitModules,
):
    """
    A name a module that does not parse defines is reported without definitions, never
    with only those of the modules that parse.
    """
    assert (
        DefinitionIndex(search=conflicted_class_headers).definitions_of(
            name=ShapeClass.TRIANGLE
        )
        == ()
    )


def test_a_hierarchy_reaching_a_module_that_does_not_parse_is_unreadable(
    conflicted_class_headers: CommitModules,
):
    """
    A class one of whose subclasses may be defined in a module that does not parse has a
    hierarchy that cannot be read; a subclass whose own hierarchy avoids that module
    can.
    """
    index = DefinitionIndex(search=conflicted_class_headers)

    assert (
        index.reads_hierarchy_of(name=ShapeClass.SHAPE),
        index.reads_hierarchy_of(name=ShapeClass.CIRCLE),
    ) == (
        False,
        True,
    )


def test_a_class_whose_hierarchy_cannot_be_read_has_an_unreadable_signature(
    conflicted_class_headers: CommitModules,
):
    """
    Making an instance of a class one of whose subclasses may be defined in a module
    that does not parse reaches a signature that cannot be read.
    """
    reader = SignatureReader(
        definitions=DefinitionIndex(search=conflicted_class_headers)
    )

    assert ClassTarget(class_name=ShapeClass.SHAPE).reachable_definitions(
        reader=reader
    ) == [ReachableDefinition(qualified_name=ShapeClass.SHAPE, signature=None)]


def test_a_property_of_a_class_whose_hierarchy_cannot_be_read_needs_review(
    conflicted_class_headers: CommitModules,
):
    """
    A property read turned into a method call on a class one of whose subclasses may be
    defined in a module that does not parse reaches a definition that is not proven.
    """
    reader = SignatureReader(
        definitions=DefinitionIndex(search=conflicted_class_headers)
    )
    target = MethodTarget(callee="area", class_name=ShapeClass.SHAPE)
    call = PropertyCall(target=target, method_name=target.callee, line=1)

    assert call.unproven_reason(
        evidence=ProofEvidence(
            signatures=BaseAndHead(base=reader, head=reader), renames=RenameMap()
        )
    ) == UnprovenPropertyCall(
        line=call.line,
        method_name=call.method_name,
        cause=UnprovenReplacement.UNREADABLE_DEFINITION,
        unproven_definitions=(
            target.qualified_method_name(class_name=target.class_name),
        ),
    )
