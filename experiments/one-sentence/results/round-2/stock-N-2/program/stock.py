"""The pieces of each item at each storage place, kept in memory."""


class Refused(Exception):
    """A request that is not allowed; answering it takes back all its writes."""

    def __init__(self, error, **details):
        super().__init__(error)
        self.answer = {"error": error, **details}


def _require_two_places(source, target):
    if source == target:
        raise Refused("same-place")


class Stock:
    def __init__(self, history, limits):
        self._history = history
        self._limits = limits
        self._counts = {}  # item -> {place -> count}

    def count_at(self, item, place):
        return self._counts.get(item, {}).get(place, 0)

    def total(self, item):
        """Return how many pieces of the item all places hold together."""
        return sum(self._counts.get(item, {}).values())

    def held_at(self, place):
        """Return how many pieces the place holds, all items together."""
        return sum(self.count_at(item, place) for item in self._counts)

    def receive(self, item, place, count):
        """Add pieces and return how many of the item are now at the place.

        Every command that puts pieces into a place does it through this, which
        keeps to the limit of the place. Undo does not, so it is never refused.
        """
        self._limits.require_room(place, self.held_at(place), count)
        return self._change(item, place, count)

    def _change(self, item, place, count):
        places = self._places_to_change(item)
        self._history.write(places, place, places.get(place, 0) + count)
        return places[place]

    def _places_to_change(self, item):
        if item not in self._counts:
            self._history.write(self._counts, item, {})
        return self._counts[item]

    def take(self, item, place, count):
        """Remove pieces and return how many of the item are left at the place."""
        have = self.count_at(item, place)
        if have < count:
            raise Refused("not-enough", have=have)
        return self._change(item, place, -count)

    def take_from_places(self, item, count):
        """Remove pieces, emptying one place after the other, fewest first.

        Return (place, count) for each place taken from, in that order.
        """
        have = self.total(item)
        if have < count:
            raise Refused("not-enough", item=item, have=have)
        taken = []
        for place, held in self._places_fewest_first(item):
            part = min(held, count)
            if part:
                self._change(item, place, -part)
                taken.append((place, part))
                count -= part
        return taken

    def _places_fewest_first(self, item):
        """Like places_of, but by count; equal counts stay by place name."""
        return sorted(self.places_of(item), key=lambda entry: entry[1])

    def move(self, item, source, target, count):
        """Bring pieces over and return the counts now at source and target."""
        _require_two_places(source, target)
        left = self.take(item, source, count)
        return left, self.receive(item, target, count)

    def move_all(self, source, target):
        """Bring everything at source over to target, all at once.

        Return (item, count) for each item brought over, by item name.
        """
        _require_two_places(source, target)
        moved = self.items_at(source)
        # Nothing to bring over is fine even if target is over its limit.
        if moved:
            self._limits.require_room(
                target, self.held_at(target), self.held_at(source))
        for item, count in moved:
            self._change(item, source, -count)
            self._change(item, target, count)
        return moved

    def places_of(self, item):
        """Return (place, count) for each place holding the item, by place name."""
        places = self._counts.get(item, {})
        return sorted((place, count) for place, count in places.items() if count)

    def items_at(self, place):
        """Return (item, count) for each item held at the place, by item name."""
        counts = ((item, self.count_at(item, place)) for item in self._counts)
        return sorted((item, count) for item, count in counts if count)

    def totals(self):
        """Return (item, pieces in all places) for each item held, by item name."""
        totals = ((item, self.total(item)) for item in self._counts)
        return sorted((item, total) for item, total in totals if total)
