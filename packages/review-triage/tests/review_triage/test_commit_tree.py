"""
Tests for searching the Python modules of one commit for the classes inheriting from a
class.
"""

from __future__ import annotations

from enum import StrEnum

import pytest

from basstler.git.commit_tree import CommitTree
from basstler.review_triage.commit_tree import CommitModules
from basstler.review_triage.definitions import DefinitionIndex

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


@pytest.fixture
def class_headers(scratch_repository: ScratchRepository) -> CommitModules:
    """
    :return: The modules of a commit holding the class header dataset.
    """
    for module in DatasetLocation.CLASS_HEADERS.iterdir():
        scratch_repository.write(
            relative_path=module.name, content=TextFile(path=module).read()
        )
    scratch_repository.commit_everything(message="Add the classes")
    git = scratch_repository.git
    return CommitModules(
        tree=CommitTree(git=git, commit=git.commit_at(reference="HEAD"))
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
