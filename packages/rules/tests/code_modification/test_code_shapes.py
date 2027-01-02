"""
Tests for :mod:`basstler.code_modification.code_shapes`: the parts the shapes giving a
value to a key save, and the calls of a named attribute.
"""

from __future__ import annotations

import libcst
import pytest
from libcst import matchers

from basstler.code_modification.code_shapes import (
    AttributeCall,
    DictionaryEntry,
    ItemAssignment,
    KeyedValue,
    KeyedValuePart,
    KeywordArgument,
)
from basstler.code_modification.positions import PositionedModule

# %% values given to a key


@pytest.mark.parametrize(
    ("shape", "source", "key", "value"),
    [
        (DictionaryEntry, "{'colour': red}", "'colour'", "red"),
        (KeywordArgument, "paint(wall, colour=red)", "colour", "red"),
        (ItemAssignment, "wall['colour'] = red", "'colour'", "red"),
    ],
)
def test_the_key_and_the_value_are_saved(
    shape: type[KeyedValue], source: str, key: str, value: str
):
    """
    Each shape saves the same two parts.
    """
    module = PositionedModule.from_source(source=source)
    [node] = shape.nodes_in(module=module)

    parts = shape.captures(node=node)

    assert {
        name: module.module.code_for_node(part) for name, part in parts.items()
    } == {
        KeyedValuePart.KEY: key,
        KeyedValuePart.VALUE: value,
    }


@pytest.mark.parametrize(
    ("source", "is_matched"),
    [
        ("wall['colour'] = red", True),
        ("wall['height'] = red", False),
        ("door['colour'] = red", False),
        ("wall = red", False),
    ],
)
def test_a_target_is_matched_by_its_key_and_its_container(
    source: str, is_matched: bool
):
    """
    Only the item with both the key and the container matches.
    """
    [line] = libcst.parse_module(source).body
    [assignment] = line.body
    target = ItemAssignment.matcher_of_target(
        key=matchers.SimpleString("'colour'"), container=matchers.Name("wall")
    )

    assert matchers.matches(assignment.targets[0], target) is is_matched


# %% calls


@pytest.mark.parametrize(
    ("source", "is_matched"),
    [
        ("wall.paint(red)", True),
        ("wall.paint(red, twice=True)", True),
        ("wall.paint(blue)", False),
        ("wall.paint()", False),
        ("wall.scrape(red)", False),
        ("paint(red)", False),
    ],
)
def test_a_call_is_matched_by_its_attribute_and_first_arguments(
    source: str, is_matched: bool
):
    """
    What follows the first arguments does not matter.
    """
    call = AttributeCall.matcher_of_attribute(
        attribute_name="paint", first_arguments=[matchers.Name("red")]
    )

    assert matchers.matches(libcst.parse_expression(source), call) is is_matched
