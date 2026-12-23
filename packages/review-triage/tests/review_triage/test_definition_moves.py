"""
Detecting a definition moved from one module to another as a rename of its dotted path,
and triaging the imports that follow it.
"""

from __future__ import annotations

from dataclasses import replace
from enum import StrEnum
from pathlib import PurePosixPath

import pytest

from basstler.review_triage.comparison import MechanicalChange
from basstler.review_triage.definition_moves import DefinitionMoveDetection
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.review_triage.renames import Rename, RenameDecisions
from basstler.review_triage.triage import PullRequestTriager

from basstler_testing.scratch_repository import ScratchRepository
from .conftest import committed_pull_request
from .samples import DefinitionMoveFromMovedModuleSample, DefinitionMoveSample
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
            replace(change, head_text=head_text)
            if change.path == DefinitionMoveFile.MOVED_IN_MODULE.path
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
                old="package.board.Field",
                new="package.record.Field",
                found_by=DefinitionMoveDetection(),
            ),
            Rename(
                old="package.board.Priority",
                new="package.priority.Priority",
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
                old="package.old_home.Route",
                new="package.route.Route",
                found_by=DefinitionMoveDetection(),
            ),
        )
    )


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
