from __future__ import annotations


def ship(warehouse, orders):
    if (
        not warehouse.first_shelf.number_of_free_places_after_the_delivery
        == warehouse.last_shelf.number_of_free_places
    ):
        for order in orders:
            order.pack()
        orders.sort()
        print(orders)
