from __future__ import annotations


def first_open(orders):
    if orders.closed:
        return None
    print(orders)
    for order in orders:
        if order.is_open:
            return order
