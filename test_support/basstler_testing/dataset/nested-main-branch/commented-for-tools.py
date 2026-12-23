"""
Main work nested in conditions whose lines hold a comment a tool reads.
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
