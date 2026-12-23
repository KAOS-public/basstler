"""
Tests that every sample function is found to do exactly what its docstring states.
"""

from __future__ import annotations

import ast

import pytest

from basstler.code_catalogue.effects.certainty import Assumption
from basstler.code_catalogue.effects.facts import FactsOfCommit

from basstler_testing.constants.paths import CodeCatalogueSample

from .stated_facts import StatedFacts


@pytest.mark.parametrize(
    "module",
    sorted(
        path.name.removesuffix(".py.txt")
        for path in CodeCatalogueSample.EFFECTS.value.glob("*.py.txt")
    ),
)
def test_functions_do_what_their_docstrings_state(
    sample_facts: FactsOfCommit, module: str
):
    """
    Each docstring beside the code lists all it does, so nothing is missing or made up.
    """
    functions = {
        key: function
        for key, function in sample_facts.functions.items()
        if key.place.qualified_name.startswith(f"{module}.")
        and not isinstance(function.unit.node, ast.Lambda)
    }
    stated = {
        key.place.qualified_name: StatedFacts.in_docstring(function)
        for key, function in functions.items()
    }
    found = {
        key.place.qualified_name: StatedFacts.found_of(function).without_unstated(
            stated[key.place.qualified_name]
        )
        for key, function in functions.items()
    }
    assert found == stated


def test_comparing_inherited_collections_rests_on_plain_operations(
    sample_facts: FactsOfCommit,
):
    """
    Comparing two tuples runs the ``__eq__`` of what they hold, whose class is not
    followed, so the answer says on what it rests.
    """
    (function,) = sample_facts.named("inheriting.compares_pairs")
    assert Assumption.OPERATIONS_ARE_PLAIN in function.known.assumptions
