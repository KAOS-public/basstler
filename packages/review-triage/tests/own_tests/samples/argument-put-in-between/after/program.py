from __future__ import annotations


class Basket:
    def __init__(self, prices=(), items=()):
        self.prices = list(prices)
        self.items = list(items)

    def names(self):
        return [item.upper() for item in self.items]


def total(numbers):
    return sum(numbers)
