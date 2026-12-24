from __future__ import annotations


def ship(orders):
    names = orders.names
    if orders:  # there is work
        # The orders are packed first.
        orders.pack()
        if names is not None:
            for name in names:
                print("name")
                print(name)
                print("packed")
            print("shipped")
