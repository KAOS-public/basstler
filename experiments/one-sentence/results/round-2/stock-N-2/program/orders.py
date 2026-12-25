"""The orders of the customers, kept in memory."""

from collections import Counter
from typing import NamedTuple

from counts import joined_by_item
from stock import Refused


class Line(NamedTuple):
    item: str
    count: int
    price: int  # cents for one piece, as it was when the order was made

    percent: int  # off this line, as it was when the order was made

    @property
    def amount(self):
        """Return the cents for the line, half a cent rounded upwards."""
        hundredths = self.count * self.price * (100 - self.percent)
        # In whole numbers, as floats and round() would miss some half cents.
        return (hundredths + 50) // 100


class Order(NamedTuple):
    customer: str
    state: str
    lines: tuple  # a Line for each item, in the order first given

    @property
    def amount(self):
        return sum(line.amount for line in self.lines)

    def count_of(self, item):
        """Return how many pieces of the item were ordered."""
        return sum(line.count for line in self.lines if line.item == item)


class Orders:
    def __init__(self, history, prices, discounts):
        self._history = history
        self._prices = prices
        self._discounts = discounts
        self._orders = {}  # number -> Order
        self._returned = {}  # (number, item) -> pieces returned

    def add(self, customer, lines):
        """Keep a new open order of the (item, count) lines; return its number."""
        number = max(self._orders, default=0) + 1
        order = Order(customer, "open", self._priced(joined_by_item(lines)))
        self._history.write(self._orders, number, order)
        return number

    def _priced(self, counts):
        """Return a Line at the present terms for each (item, count)."""
        return tuple(
            Line(item, count, self._prices.of(item),
                 self._discounts.percent_for(item, count))
            for item, count in counts)

    def open_pieces(self):
        """Return the pieces of each item in all open orders, as a Counter."""
        pieces = Counter()
        for _, order in self._open_orders():
            pieces.update({line.item: line.count for line in order.lines})
        return pieces

    def open_numbers_with(self, item):
        """Return the numbers of the open orders containing the item, ascending."""
        return sorted(number for number, order in self._open_orders()
                      if order.count_of(item))

    def _open_orders(self):
        """Return (number, Order) for each open order."""
        return ((number, order) for number, order in self._orders.items()
                if order.state == "open")

    def get(self, number):
        """Return the order with the number as given in a request, or refuse it."""
        # Not isinstance, as true is an instance of int too.
        if type(number) is int and number in self._orders:
            return self._orders[number]
        raise Refused("unknown-order")

    def get_open(self, number):
        """Like get, but also refuse an order that is not open."""
        return self._get_in_state(number, "open", "not-open")

    def _get_in_state(self, number, state, error):
        order = self.get(number)
        if order.state != state:
            raise Refused(error, state=order.state)
        return order

    def close(self, number, state):
        """Give the open order with the number its final state."""
        order = self.get_open(number)
        self._history.write(self._orders, number, order._replace(state=state))

    def add_return(self, number, item, count):
        """Note pieces returned from the shipped order with the number.

        Return how many pieces of the item could still be returned.
        """
        order = self._get_in_state(number, "shipped", "not-shipped")
        returned = self._returned.get((number, item), 0)
        left = order.count_of(item) - returned
        if count > left:
            raise Refused("too-many", left=left)
        self._history.write(self._returned, (number, item), returned + count)
        return left - count
