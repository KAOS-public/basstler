"""The stock of the shop: how many pieces of each item lie at each place."""

from collections import Counter, defaultdict


def positive_by_name(counts):
    """Return the (name, count) pairs with a count above 0, sorted by name."""
    return sorted((name, count) for name, count in counts if count > 0)


class PlaceFull(Exception):
    """Pieces were to be put into a place that has no room for all of them."""

    def __init__(self, room):
        super().__init__(room)
        self.room = room  # how many pieces would still have fitted


class Stock:
    def __init__(self, history):
        self._items = defaultdict(Counter)
        self._minimums = {}  # a minimum of 0 is the same as none
        self._limits = {}  # places without one hold any number
        # Whatever is kept must be written through this, so it can be undone.
        self._history = history

    def add(self, item, place, count):
        """Add pieces and return how many of the item are now at the place.

        Raise PlaceFull, adding nothing, if the place has a limit that it would
        then exceed. All pieces that are put into a place come through here.
        """
        self._check_room(place, count)
        return self._set_count(item, place, self.count(item, place) + count)

    def remove(self, item, place, count):
        """Remove pieces and return how many of the item are left at the place.

        The caller makes sure that the place holds at least that many.
        """
        return self._set_count(item, place, self.count(item, place) - count)

    def draw(self, item, count):
        """Remove pieces from the places of the item, one place after the other.

        The place with the fewest pieces of the item comes first, places with
        equally many by name. Each is emptied before the next one is used.
        Return (place, pieces removed) for each place used, in that order. The
        caller makes sure that all places together hold at least that many.
        """
        drawn = []
        for place, held in self._smallest_first(item):
            if count == 0:
                break
            part = min(held, count)
            self.remove(item, place, part)
            drawn.append((place, part))
            count -= part
        return drawn

    def _smallest_first(self, item):
        """Return (place, count) for each place holding the item, fewest first."""
        # The sort is stable: places with equally many stay sorted by name.
        return sorted(self.places(item), key=lambda pair: pair[1])

    def set_minimum(self, item, count):
        """Set how many pieces of the item should always be there."""
        self._history.write(self._minimums, item, count)

    def set_limit(self, place, count):
        """Set how many pieces, all items together, fit into the place.

        None takes the limit away.
        """
        self._history.write(self._limits, place, count)

    def close_place(self, place, target):
        """Bring all pieces at the place to the target, another place.

        The limit of the place is removed. Return (item, count) for each item
        moved, by name. Raise PlaceFull, changing nothing, if the target has no
        room for all the pieces together.
        """
        moved = self.items_at(place)
        # Checked for all at once: the error must tell the room there was before.
        self._check_room(target, sum(count for _, count in moved))
        for item, count in moved:
            self.remove(item, place, count)
            self.add(item, target, count)
        self.set_limit(place, None)
        return moved

    def _check_room(self, place, count):
        limit = self._limits.get(place)
        if limit is None:
            return
        # The place may hold more than a limit that was set later.
        room = max(limit - self.pieces_at(place), 0)
        if count > room:
            raise PlaceFull(room)

    def _missing(self, item, ordered):
        """Return how many pieces the item lacks to ship and keep its minimum.

        ordered[item], a Counter, says how many pieces of the item are to be
        shipped. The result is 0 or less if the item lacks none.
        """
        return ordered[item] + self._minimums.get(item, 0) - self.total(item)

    def shortages(self, ordered):
        """Return (item, pieces lacking) for each item lacking any, by name.

        ordered is as for _missing.
        """
        items = ordered.keys() | self._minimums.keys()
        return positive_by_name((item, self._missing(item, ordered)) for item in items)

    def low_items(self, ordered):
        """Return the set of items with fewer free pieces than their minimum.

        ordered[item], a Counter, says how many pieces of the item are as good
        as gone. The free pieces are the total less those, maybe below 0.
        """
        return {
            item
            for item, minimum in self._minimums.items()
            # A minimum of 0 is none, even with fewer than 0 pieces free.
            if minimum and self._missing(item, ordered) > 0
        }

    def _set_count(self, item, place, count):
        self._history.write(self._items[item], place, count)
        return count

    def count(self, item, place):
        """Return how many of the item are at the place."""
        return self._items.get(item, {}).get(place, 0)

    def total(self, item):
        """Return how many of the item are in all places together."""
        return sum(self._items.get(item, {}).values())

    def pieces_at(self, place):
        """Return how many pieces, all items together, are at the place."""
        return sum(self.count(item, place) for item in self._items)

    def places(self, item):
        """Return (place, count) for each place holding the item, by name."""
        return positive_by_name(self._items.get(item, {}).items())

    def items_at(self, place):
        """Return (item, count) for each item held at the place, by name."""
        return positive_by_name((item, self.count(item, place)) for item in self._items)

    def totals(self):
        """Return (item, count in all places) for each item held, by name."""
        return positive_by_name((item, self.total(item)) for item in self._items)
