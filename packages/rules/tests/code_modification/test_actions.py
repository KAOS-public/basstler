"""
Tests for :mod:`basstler.code_modification.actions`: replacing nodes, plans of actions,
and undoing both exactly.
"""

from __future__ import annotations

from concurrent.futures import Future

import libcst
import pytest

from basstler.code_modification.actions import (
    ActionPlan,
    ImportInsertion,
    NodeReplacement,
    NodeReplacements,
)
from basstler.code_modification.exceptions import ActionTargetMissingError
from basstler.code_modification.positions import PositionedModule
from basstler.text_file import TextFile

from basstler_testing.constants.paths import CodeModificationSnippet

# %% the module changed


@pytest.fixture
def two_calls() -> PositionedModule:
    """
    :return: The module calling :func:`abs` and then :func:`round`.
    """
    return PositionedModule(
        module=libcst.parse_module(
            TextFile(path=CodeModificationSnippet.TWO_CALLS).read()
        )
    )


def first_call_replacement(module: PositionedModule, name: str) -> NodeReplacement:
    """
    :param module: A module whose first call is to be renamed.
    :param name: The name the call's function gets.
    :return: The replacement of that call by a call of *name* with its arguments.
    """
    call, location = next(
        (node, location)
        for node, location in module.positions.items()
        if isinstance(node, libcst.Call)
    )
    return NodeReplacement(
        location=location,
        original=call,
        replacement=call.with_changes(func=libcst.Name(name)),
    )


# %% replacing a node


def test_a_replacement_changes_only_its_node(two_calls):
    """
    Replacing the first call leaves the docstring and the second call as they are.
    """
    applied = first_call_replacement(two_calls, "float").apply(target=two_calls.module)

    assert (
        applied.result.code
        == TextFile(path=CodeModificationSnippet.TWO_CALLS_FIRST_RENAMED).read()
    )


def test_the_inverse_of_a_replacement_restores_the_module_exactly(two_calls):
    """
    Undoing a replacement gives back the source it was applied to, character for
    character.
    """
    applied = first_call_replacement(two_calls, "float").apply(target=two_calls.module)

    assert (
        applied.inverse.apply(target=applied.result).result.code
        == two_calls.module.code
    )


def test_a_replacement_whose_node_is_gone_raises(two_calls):
    """
    A replacement applied a second time no longer finds the node it replaces.
    """
    replacement = first_call_replacement(two_calls, "float")
    applied = replacement.apply(target=two_calls.module)

    with pytest.raises(ActionTargetMissingError):
        replacement.apply(target=applied.result)


# %% replacing several nodes at once


@pytest.fixture
def both_calls_renamed(two_calls) -> NodeReplacements:
    """
    :return: The replacements of both calls by calls of functions with longer names,
        the last one first.
    """
    return NodeReplacements(
        replacements=tuple(
            NodeReplacement(
                location=location,
                original=node,
                replacement=node.with_changes(func=libcst.Name("absolute")),
            )
            for node, location in reversed(two_calls.positions.items())
            if isinstance(node, libcst.Call)
        )
    )


def test_replacements_made_at_once_give_what_making_them_from_the_end_gives(
    two_calls, both_calls_renamed
):
    """
    Each replacement is located in the module as it is before any of them.
    """
    one_by_one = ActionPlan(
        actions=tuple(
            sorted(
                both_calls_renamed.replacements,
                key=lambda replacement: -replacement.location.start.line,
            )
        )
    )

    assert (
        both_calls_renamed.apply(target=two_calls.module).result.code
        == one_by_one.apply(target=two_calls.module).result.code
    )


def test_the_inverse_of_several_replacements_restores_the_module_exactly(
    two_calls, both_calls_renamed
):
    """
    Every node is put back, wherever the other replacements moved it.
    """
    applied = both_calls_renamed.apply(target=two_calls.module)

    assert (
        applied.inverse.apply(target=applied.result).result.code
        == two_calls.module.code
    )


def test_several_replacements_of_which_one_node_is_gone_raise(
    two_calls, both_calls_renamed
):
    """
    None is made when the module lacks one of the nodes.
    """
    changed = first_call_replacement(two_calls, "float").apply(target=two_calls.module)

    with pytest.raises(ActionTargetMissingError):
        both_calls_renamed.apply(target=changed.result)


# %% plans


def test_a_plan_is_undone_in_the_reverse_order_it_was_applied(two_calls):
    """
    A plan whose second action changes what the first one put in place is undone
    exactly, the second action first.
    """
    first = first_call_replacement(two_calls, "float")
    renamed = PositionedModule(module=first.apply(target=two_calls.module).result)
    plan = ActionPlan(actions=(first, first_call_replacement(renamed, "int")))

    applied = plan.apply(target=two_calls.module)

    assert (
        applied.inverse.apply(target=applied.result).result.code
        == two_calls.module.code
    )


# %% inserting an import


@pytest.fixture
def imports() -> libcst.Module:
    """
    :return: The module that imports :mod:`os`.
    """
    return libcst.parse_module(TextFile(path=CodeModificationSnippet.IMPORTS).read())


def test_an_import_follows_the_last_import_of_the_module(imports):
    """
    The statement is inserted right after the module's last import.
    """
    applied = ImportInsertion(imported=TextFile).apply(target=imports)

    assert applied.result.code == (
        TextFile(path=CodeModificationSnippet.IMPORTS_WITH_TEXT_FILE).read()
    )


def test_a_class_defined_in_a_private_module_is_imported_from_its_public_one(imports):
    """
    A class is imported from the module that exports it, never from the private module
    it is defined in.
    """
    applied = ImportInsertion(imported=Future).apply(target=imports)

    assert applied.result.code == (
        TextFile(path=CodeModificationSnippet.IMPORTS_WITH_FUTURE).read()
    )


def test_an_import_joins_the_import_of_its_module():
    """
    A class of a module the module imports from is added to that import.
    """
    module = libcst.parse_module(
        TextFile(path=CodeModificationSnippet.IMPORTS_OF_TEXT_FILE_MODULE).read()
    )

    assert ImportInsertion(imported=TextFile).apply(target=module).result.code == (
        TextFile(path=CodeModificationSnippet.IMPORTS_OF_TEXT_FILE_MODULE_MERGED).read()
    )


def test_an_import_the_module_already_has_is_not_inserted_again(imports):
    """
    Inserting an import twice changes the module once.
    """
    once = ImportInsertion(imported=TextFile).apply(target=imports).result

    assert (
        ImportInsertion(imported=TextFile).apply(target=once).result.code == once.code
    )


def test_the_inverse_of_an_import_restores_the_module_exactly(imports):
    """
    Undoing the insertion gives back the source it was applied to.
    """
    applied = ImportInsertion(imported=TextFile).apply(target=imports)

    assert applied.inverse.apply(target=applied.result).result.code == imports.code


def test_the_inverse_of_an_import_already_there_changes_nothing(imports):
    """
    An insertion that changed nothing is undone by changing nothing.
    """
    once = ImportInsertion(imported=TextFile).apply(target=imports).result
    applied = ImportInsertion(imported=TextFile).apply(target=once)

    assert applied.inverse.apply(target=applied.result).result.code == once.code
