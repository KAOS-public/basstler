from __future__ import annotations


def ship(order):
    if order not in ():  # It is known.
        for item in order.items:
            item.pack()
        order.ship()
        print(order)
    # Nobody ordered it.
    else:
        raise ValueError(order)
    return order
