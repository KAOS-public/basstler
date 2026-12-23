"""The stock, orders, minimums, prices, discounts and so on, in memory."""

from collections import Counter

from history import History


class PlaceFull(Exception):
    """A place cannot take the pieces that were to be put into it."""

    def __init__(self, room):
        super().__init__(room)
        self.room = room  # how many more pieces would have fitted


class Stock:
    """How many pieces of each item are where, orders, minimums and so on.

    All that the program keeps belongs here and is written only through
    self.history, so that it can be undone.
    """

    def __init__(self):
        self.history = History()
        self._counts = {}  # item -> {place: count}
        # number -> {"customer", "state", "lines", "prices", "percents",
        #            "returned"}
        self._orders = {}
        self._minimums = {}  # item -> pieces that should be there, 0 if none
        self._prices = {}  # item -> cents for one piece
        self._discounts = {}  # item -> (least pieces in an order, percent off)
        self._limits = {}  # place -> pieces that fit, all items together
        self._recipes = {}  # kit -> {item: count} that one kit consists of

    def add(self, item, place, count):
        """Add pieces and return how many of the item are now at the place.

        Raises PlaceFull if pieces are put in and do not fit.
        """
        if count > 0:
            self._require_room(place, count)
        if item not in self._counts:
            self.history.put(self._counts, item, {})
        total = self.count_at(item, place) + count
        self.history.put(self._counts[item], place, total)
        return total

    def remove(self, item, place, count):
        """Remove pieces and return how many of the item are left at the place.

        The caller makes sure that the place holds at least that many.
        """
        return self.add(item, place, -count)

    def move_all(self, source, target):
        """Move everything at the source to the target, a different place.

        Returns (item, count) for each item moved, by name. Raises PlaceFull,
        before anything is moved, if not all of it fits the target.
        """
        held = self.items_at(source)
        # Nothing to move fits even into a place that is over its limit.
        if held:
            self._require_room(target, self._pieces_at(source))
        for item, count in held:
            self.remove(item, source, count)
            self.add(item, target, count)
        return held

    def set_limit(self, place, count):
        """Set how many pieces fit into the place."""
        self.history.put(self._limits, place, count)

    def remove_limit(self, place):
        """Let the place hold any number of pieces again."""
        self.history.remove(self._limits, place)

    def _require_room(self, place, count):
        """Raise PlaceFull if that many more pieces do not fit the place."""
        limit = self._limits.get(place)
        if limit is None:
            return
        room = limit - self._pieces_at(place)
        if count > room:
            raise PlaceFull(max(room, 0))

    def _pieces_at(self, place):
        """Return how many pieces, all items together, are at the place."""
        return sum(count for _, count in self.items_at(place))

    def count_at(self, item, place):
        """Return how many of the item are at the place."""
        return self._counts.get(item, {}).get(place, 0)

    def total_of(self, item):
        """Return how many of the item are in all places together."""
        return sum(self._counts.get(item, {}).values())

    def items_at(self, place):
        """Return (item, count) for each item held at the place, by name."""
        counts = ((item, self.count_at(item, place)) for item in self._counts)
        return sorted((item, count) for item, count in counts if count)

    def totals(self):
        """Return (item, total) for each item with pieces anywhere, by name."""
        totals = ((item, self.total_of(item)) for item in self._counts)
        return sorted((item, total) for item, total in totals if total)

    def places_of(self, item):
        """Return (place, count) for each place holding the item, by name."""
        places = self._counts.get(item, {})
        return sorted((place, count) for place, count in places.items() if count)

    def set_minimum(self, item, count):
        """Set how many of the item should always be there; 0 for none."""
        self.history.put(self._minimums, item, count)

    def low_items(self):
        """Return the set of items of which too few pieces are not ordered."""
        ordered = self._open_order_pieces()
        # A minimum of 0 is none, though the difference may be negative.
        return {item for item, minimum in self._minimums.items()
                if minimum and self._missing(item, ordered) > 0}

    def needed(self):
        """Return (item, pieces to buy) for each item to be bought, by name.

        These are the pieces missing to ship all open orders and still have
        the minimum of the item.
        """
        ordered = self._open_order_pieces()
        items = ordered.keys() | self._minimums.keys()
        missing = ((item, self._missing(item, ordered)) for item in items)
        return sorted((item, pieces) for item, pieces in missing if pieces > 0)

    def _missing(self, item, ordered):
        """Return the ordered pieces plus the minimum, less the total."""
        minimum = self._minimums.get(item, 0)
        return ordered[item] + minimum - self.total_of(item)

    def open_orders_with(self, item):
        """Return the numbers of the open orders with the item, ascending."""
        return sorted(number for number, order in self._open_orders()
                      if item in order["lines"])

    def _open_order_pieces(self):
        """Return how many of each item are in all open orders together."""
        pieces = Counter()
        for _, order in self._open_orders():
            pieces.update(order["lines"])
        return pieces

    def _open_orders(self):
        """Return (number, order) for each open order."""
        return ((number, order) for number, order in self._orders.items()
                if order["state"] == "open")

    def set_price(self, item, price):
        """Set what one piece of the item costs, in cents."""
        self.history.put(self._prices, item, price)

    def price_of(self, item):
        """Return what one piece costs, in cents; 0 for an item without price."""
        return self._prices.get(item, 0)

    def set_discount(self, item, least, percent):
        """Take percent off order lines of at least that many of the item."""
        self.history.put(self._discounts, item, (least, percent))

    def percent_off(self, item, count):
        """Return the percentage off a line of that many of the item."""
        least, percent = self._discounts.get(item, (0, 0))
        return percent if count >= least else 0

    def set_recipe(self, kit, parts):
        """Set what one kit consists of, as {item: count} in recipe order."""
        self.history.put(self._recipes, kit, parts)

    def recipe_of(self, kit):
        """Return {item: count} for one kit, or None if it has no recipe."""
        return self._recipes.get(kit)

    def add_order(self, customer, lines):
        """Keep a new open order and return its number.

        The lines are {item: count}, in the order in which they are shown.
        The order keeps the prices and discounts of its items as they are now.
        """
        number = max(self._orders, default=0) + 1
        prices = {item: self.price_of(item) for item in lines}
        percents = {item: self.percent_off(item, count)
                    for item, count in lines.items()}
        order = {"customer": customer, "state": "open", "lines": lines,
                 "prices": prices, "percents": percents, "returned": {}}
        self.history.put(self._orders, number, order)
        return number

    def find_order(self, number):
        """Return the order with the number, or None if there is none."""
        # Not isinstance: true and 1.0 would find order 1.
        if type(number) is not int:
            return None
        return self._orders.get(number)

    def set_order_state(self, number, state):
        """Set the state of the order, which the caller knows to exist."""
        self.history.put(self._orders[number], "state", state)

    def returned_of(self, number, item):
        """Return how many of the item came back from the existing order."""
        return self._orders[number]["returned"].get(item, 0)

    def add_return(self, number, item, count):
        """Note pieces of the item as returned from the existing order."""
        total = self.returned_of(number, item) + count
        self.history.put(self._orders[number]["returned"], item, total)
