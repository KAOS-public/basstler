"""
Pairing the top-level definitions a pull request removes with those it adds by how alike
their code is.
"""

from __future__ import annotations

import ast
from dataclasses import replace

from basstler.review_triage.definition_succession import (
    DefinitionCode,
    DefinitionSuccession,
)

from basstler.review_triage.renames import ModuleMember

from basstler_testing.scratch_repository import ScratchRepository
from .conftest import committed_pull_request
from .samples import DefinitionMoveAgainstRenameSample, DefinitionMoveAndRenameSample

# %% the closest match


def test_two_equally_close_candidates_leave_no_single_closest():
    """
    A tie between the closest candidates names neither.
    """
    assert (
        DefinitionSuccession.find_single_closest(
            likeness_by_candidate={"first": 0.5, "second": 0.5}
        )
        is None
    )


def test_a_candidate_alike_in_nothing_is_no_closest_match():
    """
    The only candidate is no match when nothing of it is alike.
    """
    assert (
        DefinitionSuccession.find_single_closest(likeness_by_candidate={"only": 0.0})
        is None
    )


def test_the_most_alike_candidate_is_the_single_closest():
    """
    The candidate more alike than every other is the closest.
    """
    assert (
        DefinitionSuccession.find_single_closest(
            likeness_by_candidate={"near": 0.9, "far": 0.4}
        )
        == "near"
    )


def test_definitions_of_different_kinds_are_alike_in_nothing():
    """
    A class and a function share no likeness, even with the same lines.
    """
    class_code = DefinitionCode(statement_type=ast.ClassDef, code_lines=("pass",))
    function_code = replace(class_code, statement_type=ast.FunctionDef)
    assert class_code.measure_likeness(other=function_code) == 0.0


# %% successors in a pull request


def test_a_definition_moved_under_a_new_name_succeeds_its_old_one(
    scratch_repository: ScratchRepository,
):
    """
    The class added in another module under another name carries on the removed one.
    """
    changes = committed_pull_request(
        scratch_repository,
        DefinitionMoveAndRenameSample.base_tree,
        DefinitionMoveAndRenameSample.head_tree,
    )
    assert DefinitionSuccession.from_changes(changes=changes).successors == {
        ModuleMember(module="package.shapes", member_name="Square"): ModuleMember(
            module="package.polygons", member_name="RegularSquare"
        )
    }


def test_a_new_namesake_does_not_succeed_a_definition_renamed_in_place(
    scratch_repository: ScratchRepository,
):
    """
    A class renamed in its module carries it on, not a new class of its old name
    elsewhere, which is then contested.
    """
    changes = committed_pull_request(
        scratch_repository,
        DefinitionMoveAgainstRenameSample.base_tree,
        DefinitionMoveAgainstRenameSample.head_tree,
    )
    succession = DefinitionSuccession.from_changes(changes=changes)
    assert succession.successors == {
        ModuleMember(module="package.geometry", member_name="Pose"): ModuleMember(
            module="package.geometry", member_name="Pose3Dimensional"
        )
    }
    assert not succession.is_uncontested(
        removed=ModuleMember(module="package.geometry", member_name="Pose"),
        added=ModuleMember(module="package.pose", member_name="Pose"),
    )
