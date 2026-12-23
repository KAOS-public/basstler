"""The stock of the shop, kept in memory."""

from amounts import less_percent
from history import History
from orders import Orders


class PlaceFull(Exception):
    """A place would hold more pieces than its limit."""

    def __init__(self, room):
        super().__init__(room)
        self.room = room  # how many more pieces would have fitted


class Stock:
    def __init__(self):
        self._pieces = {}  # item -> {place: count}
        self._minimums = {}  # item -> pieces that should be there; 0 is none
        self._prices = {}  # item -> cents for one piece
        self._discounts = {}  # item -> (pieces it starts at, percent off)
        self._limits = {}  # place -> pieces that fit, None if any
        self._recipes = {}  # kit -> its parts, each {"item", "count"}
        self.history = History()  # all writes go through it, for undo
        self.orders = Orders(self.history)  # the rest of what the shop keeps

    def add(self, item, place, count):
        """Put pieces into the place and return how many of the item are now there.

        Raise PlaceFull if they do not fit. Every command that puts pieces into
        a place has to do it through here.
        """
        self._require_room(place, count)
        return self._change(item, place, count)

    def _require_room(self, place, count):
        """Raise PlaceFull if that many more pieces do not fit into the place."""
        room = self._room_at(place)
        if room is not None and count > room:
            raise PlaceFull(room)

    def _change(self, item, place, difference):
        """Change the count of the item at the place and return the new one."""
        if item not in self._pieces:
            self.history.write(self._pieces, item, {})
        places = self._pieces[item]
        self.history.write(places, place, places.get(place, 0) + difference)
        return places[place]

    def remove(self, item, place, count):
        """Remove pieces and return how many of the item are left at the place.

        The caller makes sure that the place holds at least that many.
        """
        return self._change(item, place, -count)

    def close_place(self, place, target):
        """Bring everything at the place to the target and lift the place's limit.

        Return (item, count) for what was moved, by name. The target must be
        another place. Raise PlaceFull, before anything is moved, if not all of
        it fits.
        """
        moved = self.items_at(place)
        # All together: add() alone would only tell the room left for one item.
        self._require_room(target, _pieces_in(moved))
        for item, count in moved:
            self.remove(item, place, count)
            self.add(item, target, count)
        self.history.write(self._limits, place, None)
        return moved

    def count_at(self, item, place):
        """Return how many of the item are at the place."""
        return self._pieces.get(item, {}).get(place, 0)

    def draw(self, item, count):
        """Remove pieces from the places of the item, one place after the other.

        The place holding the fewest of the item comes first, equals by name.
        Return (place, count) for each, in the order of taking. The caller makes
        sure that all places together hold at least that many.
        """
        taken = []
        for place, held in self._smallest_first(item):
            if not count:
                break
            part = min(held, count)
            self.remove(item, place, part)
            taken.append((place, part))
            count -= part
        return taken

    def _smallest_first(self, item):
        """Return the (place, count) pairs of places_of(item), fewest first."""
        # The sort is stable: places holding equally many stay sorted by name.
        return sorted(self.places_of(item), key=lambda pair: pair[1])

    def total_of(self, item):
        """Return how many of the item are in all places together."""
        return sum(self._pieces.get(item, {}).values())

    def set_minimum(self, item, count):
        """Set how many pieces of the item should be there; 0 removes it."""
        self.history.write(self._minimums, item, count)

    def set_limit(self, place, count):
        """Set how many pieces, all items together, fit into the place."""
        self.history.write(self._limits, place, count)

    def _room_at(self, place):
        """Return how many more pieces fit into the place, None if any number."""
        limit = self._limits.get(place)
        if limit is None:
            return None
        return max(limit - _pieces_in(self.items_at(place)), 0)

    def set_price(self, item, price):
        """Set what one piece of the item costs from now on, in cents."""
        self.history.write(self._prices, item, price)

    def set_discount(self, item, least, percent):
        """Take percent off order lines of at least that many pieces from now on."""
        self.history.write(self._discounts, item, (least, percent))

    def cost_of(self, item, count):
        """Return what an order line with that many pieces of the item costs now.

        "price" is the cents for one piece, 0 if the item has no price, and
        "amount" the cents for the whole line, with any discount taken off.
        """
        price = self._prices.get(item, 0)
        amount = less_percent(price * count, self._off(item, count))
        return {"price": price, "amount": amount}

    def _off(self, item, count):
        """Return the percent off a line with that many pieces of the item."""
        least, percent = self._discounts.get(item, (0, 0))
        return percent if count >= least else 0

    def set_recipe(self, kit, parts):
        """Set what one kit consists of from now on."""
        self.history.write(self._recipes, kit, parts)

    def recipe_of(self, kit):
        """Return the parts of one kit, None if it has no recipe."""
        return self._recipes.get(kit)

    def low_items(self):
        """Return the set of items with fewer pieces than their minimum.

        Pieces in open orders do not count, so what is left may be below 0.
        """
        # A minimum of 0 is none, however many pieces are ordered.
        return {item for item in self.shortages() if self._minimums.get(item)}

    def shortages(self):
        """Return {item: pieces to buy} for every item there is too little of.

        That is what it takes to ship all open orders and still have the
        minimum of the item.
        """
        ordered = self.orders.open_pieces()
        missing = {
            item: ordered.get(item, 0)
            + self._minimums.get(item, 0)
            - self.total_of(item)
            for item in ordered.keys() | self._minimums.keys()
        }
        return {item: count for item, count in missing.items() if count > 0}

    def places_of(self, item):
        """Return (place, count) for every place holding the item, by name."""
        return _held(self._pieces.get(item, {}).items())

    def items_at(self, place):
        """Return (item, count) for every item stored at the place, by name."""
        return _held((item, self.count_at(item, place)) for item in self._pieces)

    def totals(self):
        """Return (item, count in all places) for every item in stock, by name."""
        pieces = self._pieces.items()
        return _held((item, sum(places.values())) for item, places in pieces)


def _pieces_in(counts):
    """Return how many pieces the (name, count) pairs have together."""
    return sum(count for _, count in counts)


def _held(counts):
    """Return the (name, count) pairs that have pieces, sorted by name."""
    return sorted((name, count) for name, count in counts if count)
