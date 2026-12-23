from __future__ import annotations


def ship(orders):
    names = orders.names
    if not orders:  # there is work
        return
    # The orders are packed first.
    orders.pack()
    if names is None:
        return
    for name in names:
        print("name")
        print(name)
        print("packed")
    print("shipped")
