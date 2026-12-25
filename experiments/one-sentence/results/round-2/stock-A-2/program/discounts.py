"""The quantity discounts of items, kept in memory."""
from typing import NamedTuple

from name_values import NameValues


class Discount(NamedTuple):
    fewest: int  # pieces that one order line must have at least
    percent: int  # taken off the amount of such a line


class Discounts(NameValues):
    """The Discount of each item that has one."""

    def set(self, item, discount):
        """Replace the item's discount. One of 0 percent removes it."""
        super().set(item, discount if discount.percent else None)


def line_amount(count, price, discount):
    """Return the cents for a line of `count` pieces at `price` cents each.

    `discount` is the item's Discount, or None if it has none. The amount is
    rounded to whole cents, half a cent upwards.
    """
    full = count * price
    if discount is None or count < discount.fewest:
        return full
    # In whole numbers, so that half a cent is exactly half a cent.
    return (full * (100 - discount.percent) + 50) // 100
