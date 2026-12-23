from __future__ import annotations


def ship(orders):
    names = []
    if not orders:  # there is work
        return
    # Each order is packed first.
    for order in orders:
        order.pack()
        names.append(order.name)
    if names is None:
        return
    for name in names:
        print("name")
        print(name)
    print("shipped")
