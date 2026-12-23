"""The orders of customers, kept in memory."""

from entries import joined


class Orders:
    def __init__(self, history):
        self._orders = {}  # number -> {"customer", "state", "lines"}
        # Each line is {"item", "count", "price", "amount"}.
        # Kept apart from the orders, which are shown without it.
        self._returned = {}  # (number, item) -> pieces that have come back
        self._history = history  # all writes go through it, for undo

    def add(self, customer, entries, cost_of):
        """Keep a new open order and return its number.

        cost_of(item, count) is asked now for each line, with entries for one item
        joined; the order keeps what it returns.
        """
        number = max(self._orders, default=0) + 1
        order = {
            "customer": customer,
            "state": "open",
            "lines": _with_costs(joined(entries), cost_of),
        }
        self._history.write(self._orders, number, order)
        return number

    def set_state(self, number, state):
        """Change the state of the order with the number, which must exist."""
        self._history.write(self._orders[number], "state", state)

    def open_pieces(self):
        """Return {item: pieces of it in all open orders}."""
        lines = [line for _, lines in self._open() for line in lines]
        return {entry["item"]: entry["count"] for entry in joined(lines)}

    def open_numbers(self):
        """Return {item: numbers of the open orders with it, ascending}."""
        numbers = {}
        for number, lines in self._open():
            for line in lines:
                numbers.setdefault(line["item"], []).append(number)
        return numbers

    def _open(self):
        """Return (number, lines) of every open order, by number."""
        return [
            (number, order["lines"])
            for number, order in sorted(self._orders.items())
            if order["state"] == "open"
        ]

    def returnable(self, number, item):
        """Return how many pieces of the item could still come back.

        The order with the number must exist.
        """
        lines = self._orders[number]["lines"]
        ordered = sum(line["count"] for line in lines if line["item"] == item)
        return ordered - self._returned.get((number, item), 0)

    def add_return(self, number, item, count):
        """Note that pieces of the item have come back from the order."""
        key = (number, item)
        returned = self._returned.get(key, 0) + count
        self._history.write(self._returned, key, returned)

    def find(self, number):
        """Return the order with the number, or None if there is none.

        Anything may be asked for, but only a whole number can be one.
        """
        # Not isinstance: true and 1.0 would find order 1.
        if type(number) is not int:
            return None
        return self._orders.get(number)


def _with_costs(lines, cost_of):
    """Add to each line what it costs."""
    return [{**line, **cost_of(line["item"], line["count"])} for line in lines]
