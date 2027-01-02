"""
Detecting a class attribute moved into another class as a rename of its dotted path, and
triaging the files that read it from there.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path, PurePosixPath

import pytest

from basstler.class_property import classproperty
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.old_and_new import OldAndNew
from basstler.review_triage.attribute_moves import AttributeMoveDetection
from basstler.review_triage.renames import (
    AttributeMove,
    ClassAttribute,
    ModuleMember,
    RenameDecisions,
)
from basstler.review_triage.triage import PullRequestTriager
from basstler.text_file import TextFile

from basstler_testing.scratch_repository import ScratchRepository
from .conftest import commit_trees, pull_request_between
from .samples import AttributeMoveSample

# %% the sample


class AttributeMoveFile(StrEnum):
    """
    The files of the attribute-move sample the tests change or look for.
    """

    OLD_MODULE = "tool/locations.py"
    """
    The module the member leaves.
    """

    NEW_MODULE = "tool/setup_locations.py"
    """
    The module the sample adds, holding the class the member moves into.
    """

    READER = "tool/setup.py"
    """
    A module reading nothing else from the old class than the member.
    """

    READER_OF_BOTH_CLASSES = "tool/scripts.py"
    """
    A module reading the member and another one the old class keeps.
    """

    RE_EXPORTING_USER = "tool/hooks.py"
    """
    Where the variant importing the old class from :attr:`READER` is put.
    """

    FILE_NAME_READER = "tool/names.py"
    """
    Where the variants reading the method only the old class has are put.
    """

    OTHER_LOSER = "tool/release.py"
    """
    Where the variant of a second class losing a member of the moved one's name is put.
    """

    @property
    def path(self) -> PurePosixPath:
        """
        The file's path from the root of the sample's trees.
        """
        return PurePosixPath(self)

    @classproperty
    def defining(cls) -> frozenset[PurePosixPath]:
        """
        The modules the member moves between, whose change a reviewer reads.
        """
        return frozenset({cls.OLD_MODULE.path, cls.NEW_MODULE.path})

    @classproperty
    def reading(cls) -> frozenset[PurePosixPath]:
        """
        The modules reading the member from its new class.
        """
        return frozenset({cls.READER.path, cls.READER_OF_BOTH_CLASSES.path})


def sample_move() -> AttributeMove:
    """
    :return: The move of the member the sample moves.
    """
    return AttributeMove.from_attributes(
        attributes=OldAndNew(
            old=ModuleMember(module="tool.locations", member_name="PluginLocation"),
            new=ModuleMember(
                module="tool.setup_locations", member_name="SetupPluginLocation"
            ),
        ).apply_to_each(
            function=lambda owner: ClassAttribute(
                owner=owner, attribute_name="SETUP_SCRIPT"
            )
        ),
        found_by=AttributeMoveDetection(),
    )


def attribute_move(
    *,
    scratch_repository: ScratchRepository,
    base_variants: dict[AttributeMoveFile, AttributeMoveSample] | None = None,
    head_variants: dict[AttributeMoveFile, AttributeMoveSample] | None = None,
) -> PullRequestChanges:
    """
    :param scratch_repository: The repository to commit in.
    :param base_variants: Variants of the base tree's files, by the file each replaces.
    :param head_variants: Variants of the head tree's files, likewise.
    :return: The sample, committed.
    """
    base_files, head_files = (
        tree.files()
        | {
            Path(file.path): TextFile(path=variant.path).read()
            for file, variant in (variants or {}).items()
        }
        for tree, variants in (
            (AttributeMoveSample.BASE_TREE, base_variants),
            (AttributeMoveSample.HEAD_TREE, head_variants),
        )
    )
    return pull_request_between(
        commit_trees(scratch_repository, base_files, head_files)
    )


def needing_review(*, changes: PullRequestChanges) -> frozenset[PurePosixPath]:
    """
    :param changes: A pull request.
    :return: The files of it that need review.
    """
    return frozenset(
        file.change.path
        for file in PullRequestTriager().triage(changes=changes).files_needing_review
    )


# %% detection


def test_a_member_moved_into_a_like_class_is_a_rename_of_its_path(
    scratch_repository: ScratchRepository,
):
    """
    The member keeps its name and its value, and the class it moves into has the old
    class's bases and methods.
    """
    changes = attribute_move(scratch_repository=scratch_repository)
    assert AttributeMoveDetection().decisions(changes=changes) == RenameDecisions(
        accepted=(sample_move(),)
    )


@pytest.mark.parametrize(
    "new_module",
    [
        AttributeMoveSample.OTHER_VALUE,
        AttributeMoveSample.OTHER_BASE,
        AttributeMoveSample.ADDED_METHOD,
    ],
)
def test_a_member_moved_into_an_unlike_class_is_no_rename(
    scratch_repository: ScratchRepository, new_module: AttributeMoveSample
):
    """
    A member given another value, or moved into a class of other bases or methods,
    behaves otherwise once read from its new class.
    """
    changes = attribute_move(
        scratch_repository=scratch_repository,
        head_variants={AttributeMoveFile.NEW_MODULE: new_module},
    )
    assert AttributeMoveDetection().decisions(changes=changes) == RenameDecisions()


# %% triage


def test_the_modules_reading_a_moved_member_from_its_new_class_are_mechanical(
    scratch_repository: ScratchRepository,
):
    """
    Only the modules the member moves between need review.
    """
    assert (
        needing_review(changes=attribute_move(scratch_repository=scratch_repository))
        == AttributeMoveFile.defining
    )


@pytest.mark.parametrize(
    "new_module",
    [
        AttributeMoveSample.OTHER_VALUE,
        AttributeMoveSample.OTHER_BASE,
        AttributeMoveSample.ADDED_METHOD,
    ],
)
def test_the_modules_reading_a_member_moved_into_an_unlike_class_need_review(
    scratch_repository: ScratchRepository, new_module: AttributeMoveSample
):
    """
    Each module reading the member reads something that may behave otherwise.
    """
    changes = attribute_move(
        scratch_repository=scratch_repository,
        head_variants={AttributeMoveFile.NEW_MODULE: new_module},
    )
    assert needing_review(changes=changes) == (
        AttributeMoveFile.defining | AttributeMoveFile.reading
    )


def test_dropping_the_import_another_module_reads_from_it_needs_review(
    scratch_repository: ScratchRepository,
):
    """
    A module that stops importing the old class, once it reads the member from the new
    one, needs review when another module imports the old class from it.
    """
    user = {AttributeMoveFile.RE_EXPORTING_USER: AttributeMoveSample.RE_EXPORTING_USER}
    changes = attribute_move(
        scratch_repository=scratch_repository, base_variants=user, head_variants=user
    )
    assert AttributeMoveFile.READER.path in needing_review(changes=changes)


# %% what the old class gives that the new one does not


def test_a_method_the_new_class_lacks_and_no_moved_member_reads_keeps_the_move(
    scratch_repository: ScratchRepository,
):
    """
    A method of the old class the new one lacks changes nothing for the moved member
    when the commit reads it from members that stay only.
    """
    changes = attribute_move(
        scratch_repository=scratch_repository,
        base_variants={
            AttributeMoveFile.OLD_MODULE: AttributeMoveSample.LOCATIONS_WITH_METHOD_BASE,
            AttributeMoveFile.FILE_NAME_READER: AttributeMoveSample.UNMOVED_FILE_NAME_READER,
        },
        head_variants={
            AttributeMoveFile.OLD_MODULE: AttributeMoveSample.LOCATIONS_WITH_METHOD_HEAD,
            AttributeMoveFile.FILE_NAME_READER: AttributeMoveSample.UNMOVED_FILE_NAME_READER,
        },
    )
    assert AttributeMoveDetection().decisions(changes=changes) == RenameDecisions(
        accepted=(sample_move(),)
    )


def test_a_method_the_new_class_lacks_read_from_the_moved_member_is_no_move(
    scratch_repository: ScratchRepository,
):
    """
    The moved member no longer has a method the commit reads from it.
    """
    changes = attribute_move(
        scratch_repository=scratch_repository,
        base_variants={
            AttributeMoveFile.OLD_MODULE: AttributeMoveSample.LOCATIONS_WITH_METHOD_BASE,
            AttributeMoveFile.FILE_NAME_READER: AttributeMoveSample.MOVED_FILE_NAME_READER_BASE,
        },
        head_variants={
            AttributeMoveFile.OLD_MODULE: AttributeMoveSample.LOCATIONS_WITH_METHOD_HEAD,
            AttributeMoveFile.FILE_NAME_READER: AttributeMoveSample.MOVED_FILE_NAME_READER_HEAD,
        },
    )
    assert AttributeMoveDetection().decisions(changes=changes) == RenameDecisions()


def test_a_method_the_new_class_lacks_read_from_a_function_result_is_no_move(
    scratch_repository: ScratchRepository,
):
    """
    A function may return the moved member, so a read from its result is not proven to
    come from a member that stays.
    """
    reader = {
        AttributeMoveFile.FILE_NAME_READER: AttributeMoveSample.FUNCTION_RESULT_READER
    }
    changes = attribute_move(
        scratch_repository=scratch_repository,
        base_variants=reader
        | {
            AttributeMoveFile.OLD_MODULE: AttributeMoveSample.LOCATIONS_WITH_METHOD_BASE
        },
        head_variants=reader
        | {
            AttributeMoveFile.OLD_MODULE: AttributeMoveSample.LOCATIONS_WITH_METHOD_HEAD
        },
    )
    assert AttributeMoveDetection().decisions(changes=changes) == RenameDecisions()


# %% what the same code reads in another module


def test_a_method_spelled_alike_reading_another_constant_is_no_move(
    scratch_repository: ScratchRepository,
):
    """
    Both classes define the method with the same text, but each reads the constant of
    its own module, and the two differ.
    """
    changes = attribute_move(
        scratch_repository=scratch_repository,
        base_variants={
            AttributeMoveFile.OLD_MODULE: AttributeMoveSample.LOCATIONS_WITH_ROOT_BASE
        },
        head_variants={
            AttributeMoveFile.OLD_MODULE: AttributeMoveSample.LOCATIONS_WITH_ROOT_HEAD,
            AttributeMoveFile.NEW_MODULE: AttributeMoveSample.MOVED_WITH_OTHER_ROOT,
        },
    )
    assert AttributeMoveDetection().decisions(changes=changes) == RenameDecisions()


def test_a_value_reading_a_member_moved_with_another_value_is_no_move(
    scratch_repository: ScratchRepository,
):
    """
    The member's value reads a directory that moves with it and changes, so neither is
    the same as before.
    """
    changes = attribute_move(
        scratch_repository=scratch_repository,
        head_variants={
            AttributeMoveFile.OLD_MODULE: AttributeMoveSample.MOVED_WITHOUT_DIRECTORY,
            AttributeMoveFile.NEW_MODULE: AttributeMoveSample.MOVED_WITH_OTHER_DIRECTORY,
        },
    )
    assert AttributeMoveDetection().decisions(changes=changes) == RenameDecisions()


# %% more than one class losing the name


def test_of_two_classes_losing_the_name_the_one_whose_member_moves_alike_is_moved(
    scratch_repository: ScratchRepository,
):
    """
    Another class dropping a member of the moved one's name, with another value, leaves
    the one move whose value and class match.
    """
    changes = attribute_move(
        scratch_repository=scratch_repository,
        base_variants={
            AttributeMoveFile.OTHER_LOSER: AttributeMoveSample.OTHER_LOSER_BASE
        },
        head_variants={
            AttributeMoveFile.OTHER_LOSER: AttributeMoveSample.OTHER_LOSER_HEAD
        },
    )
    assert AttributeMoveDetection().decisions(changes=changes) == RenameDecisions(
        accepted=(sample_move(),)
    )
