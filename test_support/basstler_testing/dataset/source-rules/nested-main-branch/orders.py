"""
Work nested in conditions.
"""

from __future__ import annotations


def ship(orders: list[str]) -> None:
    """
    Nest the main work.
    """
    if orders:  # violation
        print(orders)
        for order in orders:
            print(order)
        print("shipped")


def announce(orders: list[str]) -> None:
    """
    Nest a small step.
    """
    if orders:
        for order in orders:
            print(order)


def list_in_order(orders: list[str]) -> None:
    """
    Nest a flat list of steps.
    """
    if orders:
        print(orders[0])
        print(orders[1])
        print(orders[2])
        print(orders[3])


def ship_and_report(orders: list[str]) -> None:
    """
    Work after the condition.
    """
    if orders:
        print(orders)
        for order in orders:
            print(order)
        print("shipped")
    print("done")


def ship_or_wait(orders: list[str]) -> None:
    """
    Do something in the other case, too.
    """
    if orders:
        print(orders)
        for order in orders:
            print(order)
        print("shipped")
    else:
        print("waiting")


def ship_in(orders: list[str], place: str) -> None:
    """
    The end of the ``with`` block is not the end of the function.
    """
    with open(place, encoding="utf-8"):
        if orders:
            print(orders)
            for order in orders:
                print(order)
            print("shipped")


def ship_by_kind(orders: list[str], is_urgent: bool) -> None:
    """
    Choose among equal cases.
    """
    if is_urgent:
        print("urgent")
    if orders:
        print(orders)
        for order in orders:
            print(order)
        print("shipped")


def ship_and_note(orders: list[str]) -> None:
    """
    End with an extra, shorter than the work before it.
    """
    print("first")
    print("second")
    print("third")
    print("fourth")
    print("fifth")
    if orders:
        print(orders)
        for order in orders:
            print(order)
        print("noted")


def ship_when_ready(orders: list[str], is_open: bool, is_paid: bool) -> None:
    """
    Three parts are hard to read once negated.
    """
    if orders and is_open or is_paid:
        print(orders)
        for order in orders:
            print(order)
        print("shipped")
