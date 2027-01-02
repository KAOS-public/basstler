"""
Detecting a definition moved from one module to another as a rename of its dotted path,
and triaging the imports that follow it.
"""

from __future__ import annotations

from dataclasses import replace
from enum import StrEnum
from pathlib import PurePosixPath

import pytest

from basstler.git.base_and_head import BaseAndHead
from basstler.old_and_new import OldAndNew
from basstler.review_triage.comparison import (
    ChangedPart,
    MechanicalChange,
    UnprovenChange,
)
from basstler.review_triage.definition_moves import DefinitionMoveDetection
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.review_triage.renames import MemberRename, Rename, RenameDecisions
from basstler.review_triage.triage import PullRequestTriager

from basstler_testing.scratch_repository import ScratchRepository
from .conftest import committed_pull_request
from .samples import (
    DefinitionMoveAgainstRenameSample,
    DefinitionMoveAndRenameSample,
    DefinitionMoveEditedSample,
    DefinitionMoveNamespacePackageSample,
    DefinitionMovePackageRootSample,
    DefinitionMoveSameModulePathSample,
    ReviewTriageDataset,
    DefinitionMoveFromMovedModuleSample,
    DefinitionMoveSample,
    DocumentedConstantMoveSample,
)
from basstler.text_file import TextFile

# %% the sample


@pytest.fixture
def definition_move(scratch_repository: ScratchRepository) -> PullRequestChanges:
    """
    :return: The sample moving definitions between modules, committed.
    """
    return committed_pull_request(
        scratch_repository,
        DefinitionMoveSample.BASE_TREE,
        DefinitionMoveSample.HEAD_TREE,
    )


@pytest.fixture
def definition_move_from_moved_module(
    scratch_repository: ScratchRepository,
) -> PullRequestChanges:
    """
    :return: The sample moving a class out of a module it also moves, committed.
    """
    return committed_pull_request(
        scratch_repository,
        DefinitionMoveFromMovedModuleSample.BASE_TREE,
        DefinitionMoveFromMovedModuleSample.HEAD_TREE,
    )


class DefinitionMoveFile(StrEnum):
    """
    The files of the definition-move sample the tests change or look for.
    """

    MOVED_IN_MODULE = "package/priority.py"
    """
    The module the definition-move sample adds, holding only a class moved into it.
    """

    SOURCE_MODULE = "package/board.py"
    """
    The module of the definition-move sample that classes move out of.
    """

    @property
    def path(self) -> PurePosixPath:
        """
        The file's path from the root of the sample's trees.
        """
        return PurePosixPath(self)


def replace_moved_in_module(
    *, changes: PullRequestChanges, head_text: str
) -> PullRequestChanges:
    """
    :param changes: The definition-move sample.
    :param head_text: Another head version of :attr:`DefinitionMoveFile.MOVED_IN_MODULE`.
    :return: The sample with that version in place of the committed one.
    """
    return replace(
        changes,
        files=tuple(
            replace(change, texts=replace(change.texts, head=head_text))
            if change.path == DefinitionMoveFile.MOVED_IN_MODULE.path
            else change
            for change in changes.files
        ),
    )


def replace_source_module(
    *, changes: PullRequestChanges, base_text: str, head_text: str
) -> PullRequestChanges:
    """
    :param changes: The definition-move sample.
    :param base_text: Another base version of :attr:`DefinitionMoveFile.SOURCE_MODULE`.
    :param head_text: Another head version of it.
    :return: The sample with those versions in place of the committed ones.
    """
    return replace(
        changes,
        files=tuple(
            replace(
                change,
                texts=BaseAndHead(base=base_text, head=head_text),
            )
            if change.path == DefinitionMoveFile.SOURCE_MODULE.path
            else change
            for change in changes.files
        ),
    )


# %% detection


def test_a_moved_definition_is_a_rename_of_its_dotted_path(
    definition_move: PullRequestChanges,
):
    """
    A class moved out of a module that stays is renamed to its path in the module that
    now defines it, whether that module existed before or is new.
    """
    assert DefinitionMoveDetection().decisions(
        changes=definition_move
    ) == RenameDecisions(
        accepted=(
            Rename(
                identifiers=OldAndNew(
                    old="package.board.Field", new="package.record.Field"
                ),
                found_by=DefinitionMoveDetection(),
            ),
            Rename(
                identifiers=OldAndNew(
                    old="package.board.Priority", new="package.priority.Priority"
                ),
                found_by=DefinitionMoveDetection(),
            ),
        )
    )


def test_imports_following_a_moved_definition_are_mechanical(
    definition_move: PullRequestChanges,
):
    """
    A file importing the moved classes from their new modules changes only its imports,
    and the modules they move between change only by losing or receiving them.
    """
    triage = PullRequestTriager().triage(changes=definition_move)
    assert {file.change.path: file.kinds for file in triage.mechanical_files} == {
        PurePosixPath("caller.py"): frozenset({MechanicalChange.IMPORTS}),
        PurePosixPath("package/board.py"): frozenset(
            {MechanicalChange.DEFINITIONS_MOVED_OUT}
        ),
        PurePosixPath("package/record.py"): frozenset(
            {MechanicalChange.DEFINITIONS_MOVED_IN, MechanicalChange.IMPORTS}
        ),
        DefinitionMoveFile.MOVED_IN_MODULE.path: frozenset(
            {MechanicalChange.DEFINITIONS_MOVED_IN}
        ),
    }


def test_a_definition_leaving_a_moved_module_is_a_rename_of_its_dotted_path(
    definition_move_from_moved_module: PullRequestChanges,
):
    """
    A class moved out of a module the pull request also moves is renamed from its path
    in the module's base version.
    """
    assert DefinitionMoveDetection().decisions(
        changes=definition_move_from_moved_module
    ) == RenameDecisions(
        accepted=(
            Rename(
                identifiers=OldAndNew(
                    old="package.old_home.Route", new="package.route.Route"
                ),
                found_by=DefinitionMoveDetection(),
            ),
        )
    )


def test_a_new_module_of_definitions_moved_out_of_a_moved_module_is_mechanical(
    definition_move_from_moved_module: PullRequestChanges,
):
    """
    The moved module losing the class, the module receiving it with a docstring and a
    section header of its own, and the file importing it from there, are mechanical.
    """
    triage = PullRequestTriager().triage(changes=definition_move_from_moved_module)
    assert {file.change.path: file.kinds for file in triage.mechanical_files} == {
        PurePosixPath("caller.py"): frozenset({MechanicalChange.IMPORTS}),
        PurePosixPath("package/new_home.py"): frozenset(
            {MechanicalChange.DEFINITIONS_MOVED_OUT, MechanicalChange.MOVE}
        ),
        PurePosixPath("package/route.py"): frozenset(
            {MechanicalChange.DEFINITIONS_MOVED_IN}
        ),
    }


@pytest.mark.parametrize(
    "versions",
    [
        pytest.param(("board_base.py", "board_head.py"), id="section-kept"),
        pytest.param(
            ("board_base.py", "board_header_dropped_head.py"), id="header-dropped"
        ),
        pytest.param(
            ("board_emptied_section_base.py", "board_emptied_section_head.py"),
            id="section-emptied",
        ),
        pytest.param(
            ("board_emptied_section_base.py", "board_emptied_header_left_head.py"),
            id="emptied-header-left",
        ),
    ],
)
def test_a_section_header_above_definitions_moving_out_may_stay_or_go(
    definition_move: PullRequestChanges, versions: tuple[str, str]
):
    """
    A section header above definitions that move out leaves with them when they were all
    its section held, and otherwise may stay or go.
    """
    base_name, head_name = versions
    triage = PullRequestTriager().triage(
        changes=replace_source_module(
            changes=definition_move,
            base_text=TextFile(
                path=ReviewTriageDataset.SECTIONED_BOARD / base_name
            ).read(),
            head_text=TextFile(
                path=ReviewTriageDataset.SECTIONED_BOARD / head_name
            ).read(),
        )
    )
    assert {file.change.path: file.kinds for file in triage.mechanical_files}[
        DefinitionMoveFile.SOURCE_MODULE.path
    ] == frozenset({MechanicalChange.DEFINITIONS_MOVED_OUT})


# %% what a received definition may not change


@pytest.mark.parametrize(
    "head_text",
    [
        pytest.param(
            TextFile(
                path=DefinitionMoveSample.HEAD_TREE.path.joinpath(
                    DefinitionMoveFile.MOVED_IN_MODULE.path
                )
            )
            .read()
            .replace('"high"', '"urgent"'),
            id="definition-changed",
        ),
        pytest.param(
            TextFile(
                path=DefinitionMoveSample.HEAD_TREE.path.joinpath(
                    DefinitionMoveFile.MOVED_IN_MODULE.path
                )
            )
            .read()
            .replace("from enum import", "from other_enum import"),
            id="import-bound-elsewhere",
        ),
        pytest.param(
            TextFile(
                path=DefinitionMoveSample.HEAD_TREE.path.joinpath(
                    DefinitionMoveFile.MOVED_IN_MODULE.path
                )
            ).read()
            + "\n\nLIMIT = 3\n",
            id="code-of-its-own",
        ),
    ],
)
def test_a_module_receiving_a_definition_and_more_needs_review(
    definition_move: PullRequestChanges, head_text: str
):
    """
    A module receiving a moved class needs review once anything else changes in it:
    the class itself, what its imports bind, or code it adds.
    """
    triage = PullRequestTriager().triage(
        changes=replace_moved_in_module(changes=definition_move, head_text=head_text)
    )
    assert DefinitionMoveFile.MOVED_IN_MODULE.path in {
        file.change.path for file in triage.files_needing_review
    }


# %% a documented assignment moved


def test_a_moved_constant_takes_its_docstring_along(
    scratch_repository: ScratchRepository,
):
    """
    The module a documented constant leaves, the module it moves into and the file
    importing it from there are mechanical.
    """
    changes = committed_pull_request(
        scratch_repository,
        DocumentedConstantMoveSample.BASE_TREE,
        DocumentedConstantMoveSample.HEAD_TREE,
    )
    assert PullRequestTriager().triage(changes=changes).files_needing_review == ()


# %% a package kept under a directory that is not a package


def test_relative_imports_following_a_moved_definition_are_mechanical(
    scratch_repository: ScratchRepository,
):
    """
    A relative import of a moved class follows it, though the package sits under a
    directory that is not itself a package.
    """
    changes = committed_pull_request(
        scratch_repository,
        DefinitionMovePackageRootSample.BASE_TREE,
        DefinitionMovePackageRootSample.HEAD_TREE,
    )
    assert PullRequestTriager().triage(changes=changes).files_needing_review == ()


def test_a_definition_moved_within_a_namespace_package_is_a_rename_of_its_path(
    scratch_repository: ScratchRepository,
):
    """
    A class moved between two projects sharing a namespace package is renamed by its
    dotted path below the namespace package, as it is imported.
    """
    changes = committed_pull_request(
        scratch_repository,
        DefinitionMoveNamespacePackageSample.BASE_TREE,
        DefinitionMoveNamespacePackageSample.HEAD_TREE,
    )
    detection = DefinitionMoveDetection()
    assert detection.decisions(changes=changes) == RenameDecisions(
        accepted=(
            Rename(
                identifiers=OldAndNew(
                    old="tool.locations.CommitScratchFile",
                    new="tool.git.locations.CommitScratchFile",
                ),
                found_by=detection,
            ),
        )
    )


def test_the_imports_following_a_move_within_a_namespace_package_are_mechanical(
    scratch_repository: ScratchRepository,
):
    """
    Each module of the move, and the module importing the class from its new place, is
    mechanical.
    """
    changes = committed_pull_request(
        scratch_repository,
        DefinitionMoveNamespacePackageSample.BASE_TREE,
        DefinitionMoveNamespacePackageSample.HEAD_TREE,
    )
    triage = PullRequestTriager().triage(changes=changes)
    assert {file.change.path: file.kinds for file in triage.mechanical_files} == {
        PurePosixPath("core/src/tool/locations.py"): frozenset(
            {MechanicalChange.DEFINITIONS_MOVED_OUT}
        ),
        PurePosixPath("git/src/tool/git/locations.py"): frozenset(
            {MechanicalChange.DEFINITIONS_MOVED_IN}
        ),
        PurePosixPath("git/src/tool/git/commands.py"): frozenset(
            {MechanicalChange.IMPORTS}
        ),
    }


def test_a_definition_moved_between_files_of_one_dotted_path_is_mechanical(
    scratch_repository: ScratchRepository,
):
    """
    A function moved into a new file whose dotted path is the old file's leaves the old
    file reduced and the new one holding it, without either being mistaken for the
    other.
    """
    changes = committed_pull_request(
        scratch_repository,
        DefinitionMoveSameModulePathSample.BASE_TREE,
        DefinitionMoveSameModulePathSample.HEAD_TREE,
    )
    triage = PullRequestTriager().triage(changes=changes)
    assert {file.change.path: file.kinds for file in triage.mechanical_files} == {
        PurePosixPath("tests/plan/conftest.py"): frozenset(
            {MechanicalChange.DEFINITIONS_MOVED_OUT}
        ),
        PurePosixPath("packages/tool/tests/plan/conftest.py"): frozenset(
            {MechanicalChange.DEFINITIONS_MOVED_IN}
        ),
    }


# %% a definition carried on under another name


def test_a_definition_of_the_old_name_elsewhere_is_no_move_of_a_renamed_one(
    scratch_repository: ScratchRepository,
):
    """
    A class renamed in its module is no move to another module adding a class of its old
    name that its code does not carry on.
    """
    changes = committed_pull_request(
        scratch_repository,
        DefinitionMoveAgainstRenameSample.base_tree,
        DefinitionMoveAgainstRenameSample.head_tree,
    )
    assert DefinitionMoveDetection().decisions(changes=changes) == RenameDecisions()


def test_the_files_following_an_in_place_rename_beside_a_new_namesake_are_mechanical(
    scratch_repository: ScratchRepository,
):
    """
    The module renaming the class and the file using it by its new name are mechanical;
    the module adding a class of the old name is not.
    """
    changes = committed_pull_request(
        scratch_repository,
        DefinitionMoveAgainstRenameSample.base_tree,
        DefinitionMoveAgainstRenameSample.head_tree,
    )
    triage = PullRequestTriager().triage(changes=changes)
    assert {file.change.path: file.kinds for file in triage.mechanical_files} == {
        PurePosixPath("caller.py"): frozenset({MechanicalChange.RENAME}),
        PurePosixPath("package/geometry.py"): frozenset({MechanicalChange.RENAME}),
    }
    assert {file.change.path for file in triage.files_needing_review} == {
        PurePosixPath("package/pose.py")
    }


def test_a_definition_moved_under_a_new_name_is_a_rename_of_its_dotted_path(
    scratch_repository: ScratchRepository,
):
    """
    A class moved to another module under a new name its uses take on is renamed to its
    path there.
    """
    changes = committed_pull_request(
        scratch_repository,
        DefinitionMoveAndRenameSample.base_tree,
        DefinitionMoveAndRenameSample.head_tree,
    )
    detection = DefinitionMoveDetection()
    assert detection.decisions(changes=changes) == RenameDecisions(
        accepted=(
            MemberRename(
                identifiers=OldAndNew(
                    old="package.shapes.Square", new="package.polygons.RegularSquare"
                ),
                found_by=detection,
            ),
        )
    )


def test_the_files_of_a_definition_moved_under_a_new_name_are_mechanical(
    scratch_repository: ScratchRepository,
):
    """
    The module the class leaves, the module receiving it renamed, and the file importing
    it by its new name from there are mechanical.
    """
    changes = committed_pull_request(
        scratch_repository,
        DefinitionMoveAndRenameSample.base_tree,
        DefinitionMoveAndRenameSample.head_tree,
    )
    assert PullRequestTriager().triage(changes=changes).files_needing_review == ()


# %% the reason a moved definition needs review


def test_a_reworded_docstring_of_a_moved_definition_is_named_on_its_line_in_the_file(
    scratch_repository: ScratchRepository,
):
    """
    The line of the reason counts from the top of the module the definition moved into,
    not from the definition.
    """
    changes = committed_pull_request(
        scratch_repository,
        DefinitionMoveEditedSample.base_tree,
        DefinitionMoveEditedSample.head_tree,
    )
    (verdict,) = PullRequestTriager().triage(changes=changes).files_needing_review
    lines_above_reworded_text = verdict.change.texts.head.splitlines().index(
        "    The first piece to move."
    )
    assert verdict.reasons == (
        UnprovenChange(
            line=lines_above_reworded_text, changed_part=ChangedPart.DOCSTRING
        ),
    )
