"""The orders of the customers."""

from collections import Counter, defaultdict
from typing import NamedTuple

from joining import join_lines


class OrderLine(NamedTuple):
    """One item of an order."""

    item: str
    count: int
    price: int  # of one piece without discount, as when the order was made
    amount: int  # what the whole line costs, discount taken off


def discounted(cents, percent):
    """Take the percentage off and round to whole cents, half a cent upwards."""
    # Whole numbers only: a float could miss the half cent.
    return (cents * (100 - percent) + 50) // 100


class Orders:
    def __init__(self, history):
        self._orders = {}
        self._returned = {}  # pieces returned, by (order number, item)
        # Whatever is kept must be written through this, so it can be undone.
        self._history = history

    def add(self, customer, lines, price_of, percent_for):
        """Keep a new open order and return its number.

        price_of(item) gives the price that the order keeps for the item, and
        percent_for(item, count) the discount on its line.
        """
        number = max(self._orders, default=0) + 1
        priced = []
        for item, count in join_lines(lines):
            price = price_of(item)
            amount = discounted(count * price, percent_for(item, count))
            priced.append(OrderLine(item, count, price, amount))
        order = {"customer": customer, "state": "open", "lines": priced}
        self._history.write(self._orders, number, order)
        return number

    def set_state(self, number, state):
        """Give the order with this number, which there is, another state."""
        # A new dict: the history keeps the old one to bring it back.
        order = {**self._orders[number], "state": state}
        self._history.write(self._orders, number, order)

    def open_pieces(self):
        """Return how many pieces of each item all open orders ask for."""
        pieces = Counter()
        for _, line in self._open_lines():
            pieces[line.item] += line.count
        return pieces

    def open_numbers(self):
        """Return the numbers, ascending, of the open orders with each item.

        An item that no open order contains is not among the keys.
        """
        numbers = defaultdict(list)
        # An order has one line per item, so no number comes twice.
        for number, line in self._open_lines():
            numbers[line.item].append(number)
        return dict(numbers)

    def _open_lines(self):
        """Yield (order number, line) for all open orders, by number."""
        for number, order in sorted(self._orders.items()):
            if order["state"] == "open":
                for line in order["lines"]:
                    yield number, line

    def returnable(self, number, item):
        """Return how many pieces of the item can still come back from the order.

        There is an order with this number.
        """
        lines = self._orders[number]["lines"]
        ordered = sum(line.count for line in lines if line.item == item)
        return ordered - self._returned.get((number, item), 0)

    def take_back_pieces(self, number, item, count):
        """Note that pieces of the item were returned from the order."""
        key = (number, item)
        self._history.write(self._returned, key, self._returned.get(key, 0) + count)

    def find(self, number):
        """Return the order with this number, or None if there is none."""
        # The exact type keeps out true and 1.0, which would find order 1.
        if type(number) is not int:
            return None
        return self._orders.get(number)
