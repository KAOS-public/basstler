"""
Tests for :mod:`basstler.plan.waits.python_definitions`: what a file defines, and where.
"""

from __future__ import annotations

import pytest

from basstler.plan.waits.python_definitions import PythonDefinitions
from basstler.text_file import TextFile

from basstler_testing.constants.paths import DatasetLocation

MODULE = TextFile(
    path=DatasetLocation.DEPENDENCY_USE / "definitions" / "shop.py"
).read()
"""
A module with a constant, a decorated class with a field and a method, and a function.
"""


def line_number_of(*, text: str) -> int:
    """
    :param text: A piece of one line of :data:`MODULE`.
    :return: The number of the first line holding it.
    """
    return next(
        number
        for number, line in enumerate(MODULE.splitlines(), start=1)
        if text in line
    )


def test_every_definition_is_listed_but_no_import_and_no_local():
    """
    A function's own variables are nothing another file can name.
    """
    assert PythonDefinitions(text=MODULE).qualified_names == {
        "OPENING_HOUR",
        "Shop",
        "Shop.shelf_count",
        "Shop.restock",
        "is_open",
    }


@pytest.mark.parametrize(
    ("text", "innermost"),
    [
        ("OPENING_HOUR = 9", "OPENING_HOUR"),
        ("@dataclass", "Shop"),
        ("shelf_count: int", "Shop.shelf_count"),
        ("delivered = ", "Shop.restock"),
        ("import dataclass", None),
    ],
)
def test_a_line_belongs_to_the_innermost_definition(text: str, innermost: str | None):
    """
    A method's line is the method's, and a decorator's is what it decorates.
    """
    definitions = PythonDefinitions(text=MODULE)
    assert definitions.innermost_at(line_number=line_number_of(text=text)) == innermost


def test_a_line_is_credited_to_the_innermost_of_the_given_definitions():
    """
    A line of a new method counts for the class that stood before it.
    """
    definitions = PythonDefinitions(text=MODULE)
    assert (
        definitions.innermost_at(
            line_number=line_number_of(text="delivered = "), among=frozenset({"Shop"})
        )
        == "Shop"
    )
