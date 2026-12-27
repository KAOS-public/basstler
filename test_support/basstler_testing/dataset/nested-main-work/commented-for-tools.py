"""
Main work nested in conditions the fix leaves to a person.
"""

from __future__ import annotations


def ship(orders):
    """
    Leave the work out of the measured coverage.
    """
    if orders:  # pragma: no cover
        for order in orders:
            print(order)
        print(orders)
        print("shipped")


def ship_or_refuse(orders):
    """
    Silence a type checker on the condition.
    """
    if orders.are_open:  # type: ignore[attr-defined]
        for order in orders:
            print(order)
        print(orders)
        print("shipped")
    else:
        raise ValueError(orders)


def ship_rarely(orders):
    """
    Leave the work out of the measured coverage, in the second comment of the line.
    """
    if orders:  # rare  # pragma: no cover
        for order in orders:
            print(order)
        print(orders)
        print("shipped")


def ship_or_give_up(orders):
    """
    Silence a type checker on the other case.
    """
    if orders:
        for order in orders:
            print(order)
        print(orders)
        print("shipped")
    else:  # type: ignore
        raise ValueError(orders)


def count_shipped():
    """
    Declare an outer name in the main work, which the other case reads.
    """
    shipped = 0

    def ship_and_count(orders):
        """
        Count what is shipped.
        """
        if orders:
            nonlocal shipped
            for order in orders:
                shipped = order
            print(shipped)
            print("shipped")
        else:
            print(shipped)
            return

    return ship_and_count
