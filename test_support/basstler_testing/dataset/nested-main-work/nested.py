"""
Main work nested in conditions whose other case only leaves.
"""

from __future__ import annotations


def ship(orders: list[str]) -> None:
    """
    Nest the main work at the end of a function.
    """
    if orders:  # violation
        print(orders)
        for order in orders:
            print(order)
        print("shipped")


async def ship_later(orders: list[str]) -> None:
    """
    Nest the main work at the end of an asynchronous function.
    """
    if orders:  # violation
        print(orders)
        async for order in orders:
            print(order)
        print("shipped")


def ship_each(orders: list[str]) -> None:
    """
    Nest the main work at the end of a round of a loop.
    """
    for order in orders:
        if order:  # violation
            print(order)
            for part in order:
                print(part)
            print("shipped")


def ship_or_refuse(orders: list[str]) -> None:
    """
    Raise in the other case, in the middle of a function.
    """
    if orders:  # violation
        print(orders)
        for order in orders:
            print(order)
        print("shipped")
    else:
        raise ValueError(orders)
    print("done")


def ship_measured(orders: list[str]) -> None:
    """
    Nest the main work in a condition whose line a tool reads.
    """
    if orders:  # pragma: no cover  # violation
        print(orders)
        for order in orders:
            print(order)
        print("shipped")


class Depot:
    """
    Raise in the other case, in a class body.
    """

    if __debug__:  # violation
        print("open")
        for door in range(2):
            print(door)
        print("ready")
    else:
        raise SystemExit
