"""
Tests for :mod:`basstler.code_modification.symbolic_expression`: code written as the
Python expression it stands for.
"""

from __future__ import annotations

import os
from pathlib import Path

import libcst
import pytest

from basstler.code_modification.symbolic_expression import SymbolicExpression

# %% attributes and calls


@pytest.mark.parametrize(
    ("operand", "expected"),
    [
        ("path", "path.parent"),
        ("self.path", "self.path.parent"),
        ("paths[0]", "paths[0].parent"),
        ("Path(name)", "Path(name).parent"),
        ("root / name", "(root / name).parent"),
        ("(root / name)", "(root / name).parent"),
        ("first or second", "(first or second).parent"),
    ],
)
def test_an_attribute_is_read_of_the_whole_expression(operand: str, expected: str):
    """
    An expression that binds looser than an attribute is put in parentheses, once.
    """
    expression = SymbolicExpression(syntax_tree=libcst.parse_expression(operand))
    assert expression.parent.source == expected


def test_a_class_or_module_is_called_and_read_by_its_name():
    """
    What is written reads as the code it gives.
    """
    environment = SymbolicExpression.naming(named=os).environ
    path = SymbolicExpression.naming(named=Path)(environment.syntax_tree)

    assert path.as_posix().source == "Path(os.environ).as_posix()"


def test_an_expression_is_passed_by_position_or_by_keyword():
    """
    An argument is written the way it is passed.
    """
    name = libcst.Name("name")
    call = SymbolicExpression.naming(named=Path).build(name, parent=name)

    assert call.source == "Path.build(name, parent=name)"


def test_a_call_keeps_the_layout_of_the_call_it_follows():
    """
    Only what is called changes: the arguments, their commas and their lines stay.
    """
    call = libcst.ensure_type(
        libcst.parse_expression("remove(\n    tree,\n    quietly=True,\n)"), libcst.Call
    )
    assert SymbolicExpression.naming(named=Path).called_as_in(call=call).source == (
        "Path(\n    tree,\n    quietly=True,\n)"
    )
