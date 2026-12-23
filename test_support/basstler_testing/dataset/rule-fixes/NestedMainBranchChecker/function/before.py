from __future__ import annotations


def ship(orders):
    names = []
    if orders:  # there is work
        # Each order is packed first.
        for order in orders:
            order.pack()
            names.append(order.name)
        if names is not None:
            for name in names:
                print("name")
                print(name)
            print("shipped")
