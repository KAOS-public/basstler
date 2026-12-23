"""The orders of the customers, kept in memory."""

from collections import Counter
from dataclasses import dataclass, field

from refusal import Refused


@dataclass
class Order:
    customer: str
    counts: Counter  # item -> count, in the order the items were first given
    prices: dict  # item -> price of one piece when the order was made
    percents: dict  # item -> percent off its line, fixed when the order was made
    state: str = "open"
    returned: Counter = field(default_factory=Counter)  # item -> count

    def priced_lines(self):
        """Return (item, count, price, amount) for each line, in order."""
        return [(item, count, self.prices[item], self._line_amount(item))
                for item, count in self.counts.items()]

    def _line_amount(self, item):
        """Return the cents of the line, half a cent rounded upwards."""
        full = self.counts[item] * self.prices[item]
        # In whole numbers: floats would not hit the half cents exactly.
        return (full * (100 - self.percents[item]) + 50) // 100


class Orders:
    def __init__(self, history):
        self._orders = {}  # number -> Order
        self._history = history

    def add(self, customer, counts, price_of, percent_for):
        """Keep a new order of item -> count and return its number.

        The order keeps the price that price_of gives for each item now, and
        the percent off that percent_for gives for each item and its count.
        """
        number = max(self._orders, default=0) + 1
        prices = {item: price_of(item) for item in counts}
        percents = {item: percent_for(item, count)
                    for item, count in counts.items()}
        self._history.write(
            self._orders, number, Order(customer, counts, prices, percents))
        return number

    def open_pieces(self):
        """Return item -> count of the pieces in all open orders together."""
        pieces = Counter()
        for order in self._open().values():
            pieces.update(order.counts)
        return pieces

    def open_numbers(self, item):
        """Return the numbers of the open orders with the item, ascending."""
        return sorted(number for number, order in self._open().items()
                      if item in order.counts)

    def _open(self):
        """Return number -> order for the orders that are open."""
        return {number: order for number, order in self._orders.items()
                if order.state == "open"}

    def find(self, number):
        """Return the order of this number.

        Raises Refused if the number is no whole number of an existing order.
        """
        # Not isinstance, nor the lookup alone: true and 1.0 would find 1.
        if type(number) is not int or number not in self._orders:
            raise Refused("unknown-order")
        return self._orders[number]

    def find_open(self, number):
        """Return the order of this number if it is still open.

        Raises Refused if there is no such order or it is not open.
        """
        return self._find_in_state(number, "open", "not-open")

    def find_shipped(self, number):
        """Return the order of this number if it has been shipped.

        Raises Refused if there is no such order or it is not shipped.
        """
        return self._find_in_state(number, "shipped", "not-shipped")

    def _find_in_state(self, number, state, error):
        """Return the order of this number if it is in the state.

        Raises Refused if there is no such order, or with the error if it is
        in another state.
        """
        order = self.find(number)
        if order.state != state:
            raise Refused(error, state=order.state)
        return order

    def take_back(self, order, item, count):
        """Note pieces as returned and return how many could still be.

        Raises Refused, changing nothing, if count is more than what was
        ordered of the item and not yet returned.
        """
        left = order.counts[item] - order.returned[item]
        if count > left:
            raise Refused("too-many", left=left)
        self._history.write(order.returned, item, order.returned[item] + count)
        return left - count

    def set_state(self, order, state):
        self._history.write(vars(order), "state", state)
