from __future__ import annotations


def ship(order):
    # Nobody ordered it.
    if order in ():
        raise ValueError(order)
    # It is known.
    for item in order.items:
        item.pack()
    order.ship()
    print(order)
    return order
