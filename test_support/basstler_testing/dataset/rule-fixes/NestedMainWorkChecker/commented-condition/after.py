from __future__ import annotations


def ship(orders):
    for order in orders:
        if (
            # An order without a price waits.
            order.price
        ):
            continue
        for item in order.items:
            item.hold()
        order.hold()
        print(order)


def hold(order):
    if (
        order.price
        # The price arrives last.
        is not None
    ):
        return
    for item in order.items:
        item.hold()
    order.hold()
    print(order)
