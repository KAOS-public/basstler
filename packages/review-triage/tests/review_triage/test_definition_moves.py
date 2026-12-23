"""
Detecting a definition moved from one module to another as a rename of its dotted path,
and triaging the imports that follow it.
"""

from __future__ import annotations

import pytest

from basstler.review_triage.definition_moves import DefinitionMoveDetection
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.review_triage.renames import Rename, RenameDecisions

from basstler_testing.scratch_repository import ScratchRepository
from .conftest import committed_pull_request
from .samples import DefinitionMoveFromMovedModuleSample, DefinitionMoveSample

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
