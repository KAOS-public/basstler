"""The orders of customers, kept in memory."""
from collections import Counter
from functools import partial
from typing import NamedTuple

from lists import join_lines
from refusal import Refusal


class UnknownOrder(Refusal):
    """There is no order with the number asked for."""

    error = "unknown-order"


class NotOpen(Refusal):
    """The order is in a state that allows no further change."""

    error = "not-open"


class NotShipped(Refusal):
    """The order has not been shipped, so nothing of it can come back."""

    error = "not-shipped"


class TooMany(Refusal):
    """More pieces are to be returned than can still come back.

    `left` says how many can.
    """

    error = "too-many"


def read_order_number(request, field):
    """Return the whole number under the field.

    Raise UnknownOrder if there is none there. Whether an order has that number
    is for Orders to say.
    """
    value = request.get(field)
    # Not isinstance(), which would let true pass as the number 1.
    if type(value) is int:
        return value
    raise UnknownOrder


class Order(NamedTuple):
    customer: str
    counts: dict  # item -> count, in the order in which they are shown
    prices: dict  # item -> cents for one piece, as when the order was made
    discounts: dict  # item -> Discount or None, as when the order was made
    returned: dict  # item -> pieces brought back, never altered in place
    state: str = "open"


class Orders:
    def __init__(self, history):
        self._orders = {}  # number -> Order
        self._history = history

    def add(self, customer, lines, price_of, discount_of):
        """Keep a new open order and return its number.

        `price_of` says what one piece of an item costs now, `discount_of` which
        discount it has now.
        """
        number = max(self._orders, default=0) + 1
        self._history.note(partial(self._orders.pop, number))
        counts = join_lines(lines)
        prices = {item: price_of(item) for item in counts}
        discounts = {item: discount_of(item) for item in counts}
        self._orders[number] = Order(customer, counts, prices, discounts,
                                     returned={})
        return number

    def find(self, number):
        """Return the order with the number. Raise UnknownOrder if none has it."""
        if number not in self._orders:
            raise UnknownOrder
        return self._orders[number]

    def find_open(self, number):
        """Return the open order with the number.

        Raise UnknownOrder if no order has it, NotOpen if that one is not open.
        """
        return self._find_in_state(number, "open", NotOpen)

    def _find_in_state(self, number, state, refusal):
        """Return the order with the number if it is in the state.

        Raise UnknownOrder if no order has it, `refusal` with the order's state
        if that one is in another.
        """
        order = self.find(number)
        if order.state != state:
            raise refusal(state=order.state)
        return order

    def open_pieces(self):
        """Return a Counter of the pieces of each item in all open orders."""
        pieces = Counter()
        for _, order in self._open_orders():
            pieces.update(order.counts)
        return pieces

    def open_numbers(self, item):
        """Return the numbers of the open orders with the item, ascending."""
        return sorted(number for number, order in self._open_orders()
                      if item in order.counts)

    def _open_orders(self):
        """Return (number, order) for each open order."""
        return [(number, order) for number, order in self._orders.items()
                if order.state == "open"]

    def set_state(self, number, state):
        self._alter(number, state=state)

    def take_back(self, number, item, count):
        """Count pieces of a shipped order as returned.

        Return how many of the item can still be returned. Raise UnknownOrder,
        NotShipped or TooMany, changing nothing, if these cannot be.
        """
        order = self._find_in_state(number, "shipped", NotShipped)
        returned = order.returned.get(item, 0)
        left = order.counts.get(item, 0) - returned
        if count > left:
            raise TooMany(left=left)
        self._alter(number, returned={**order.returned, item: returned + count})
        return left - count

    def _alter(self, number, **changes):
        """Replace values of the order with the number, noting how it was."""
        order = self.find(number)
        self._history.note(partial(self._orders.__setitem__, number, order))
        self._orders[number] = order._replace(**changes)
