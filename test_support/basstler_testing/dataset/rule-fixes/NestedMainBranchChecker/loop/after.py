from __future__ import annotations


def ship(orders, limit):
    for order in orders:
        if not (order.price == limit or order.is_free):
            continue
        for item in order.items:
            item.pack()
        order.ship()
        print(order)
        # Nothing is left to do.
    else:
        print("all seen")
