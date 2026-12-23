"""
Tests for telling which functions a change touches.
"""

from __future__ import annotations

from pathlib import PurePosixPath

from basstler.flows_from_tests.changed_functions import (
    FunctionChangeKind,
    SourceChange,
)
from basstler.git.commit_range import FileVersions

from .shop import BASE, SELLING, ShopFunction, shop_change


def test_each_function_whose_code_differs_is_listed_with_what_happened_to_it():
    """
    Added, removed and edited functions are told apart.
    """
    kinds = {name: function.kind for name, function in shop_change().functions.items()}

    assert kinds == {
        ShopFunction.SELL: FunctionChangeKind.EDITED,
        ShopFunction.PRICE: FunctionChangeKind.EDITED,
        ShopFunction.VOUCHER: FunctionChangeKind.ADDED,
    }


def test_documentation_comments_and_layout_change_no_function():
    """
    Only a difference in the code itself counts.
    """
    text = BASE.text(SELLING)
    reworded = text.replace("Say hello.", "Greet the customer.").replace(
        "return price + 1", "return (  # the tax\n            price + 1\n        )"
    )
    change = SourceChange(
        files=(FileVersions(path=SELLING, base_text=text, head_text=reworded),)
    )

    assert reworded != text
    assert change.functions == {}


def test_a_function_of_a_removed_file_is_removed():
    """
    A file only the base holds takes its functions with it.
    """
    change = SourceChange(
        files=(FileVersions(path=SELLING, base_text=BASE.text(SELLING)),)
    )

    assert {function.kind for function in change.functions.values()} == {
        FunctionChangeKind.REMOVED
    }


def test_a_moved_file_with_the_same_code_changes_no_function():
    """
    A new path alone is no change of a function.
    """
    moved = PurePosixPath("packages/shop/src/shop/till.py")
    text = BASE.text(SELLING)
    change = SourceChange(
        files=(
            FileVersions(
                path=moved, previous_path=SELLING, base_text=text, head_text=text
            ),
        )
    )

    assert change.functions == {}
    assert change.base_names == {str(SELLING): str(moved)}


def test_the_difference_shows_the_functions_own_lines_alone():
    """
    The lines of other functions in the file stay out.
    """
    price = shop_change().functions[ShopFunction.PRICE]

    assert price.difference() == (
        "     @staticmethod",
        "     def price_with_tax(price: int) -> int:",
        "-        return price + 1",
        "+        return price + 2",
    )
