from __future__ import annotations


def first_open(orders):
    if not orders.closed:
        print(orders)
        for order in orders:
            if order.is_open:
                return order
