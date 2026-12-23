"""The stock of the shop, kept in memory."""

from collections import Counter, defaultdict

from refusal import Refused


class Stock:
    def __init__(self, history):
        self._pieces = defaultdict(Counter)  # item -> place -> count
        self._minimums = Counter()  # item -> count, 0 meaning no minimum
        self._limits = Counter()  # place -> count, 0 meaning no limit
        self._history = history

    def set_minimum(self, item, count):
        """Set how many pieces of the item should always be there."""
        self._history.write(self._minimums, item, count)

    def set_limit(self, place, count):
        """Set how many pieces, all items together, fit into the place."""
        self._history.write(self._limits, place, count)

    def low_items(self, promised):
        """Return the items of which there are fewer than their minimum.

        The promised pieces, item -> count, do not count as there. They may be
        more than all places hold, yet without a minimum no item is ever low.
        """
        # An item without a minimum can be missing, but it is never low.
        return {item for item in self.missing(promised) if self._minimums[item]}

    def missing(self, promised):
        """Return item -> pieces lacking for the promises and the minimum.

        That many must come in so that the promised pieces, item -> count, can
        go and the minimum is still there. Items lacking none are left out.
        """
        wanted = Counter(promised)
        wanted.update(self._minimums)
        return {item: count - self.total(item)
                for item, count in wanted.items() if count > self.total(item)}

    def add(self, item, place, count):
        """Put pieces in and return how many of the item are now at the place.

        Every command that puts pieces into a place does so here. Raises
        Refused, changing nothing, if the place would exceed its limit.
        """
        self._require_room(place, count)
        return self._change(item, place, count)

    def take(self, item, place, count):
        """Remove pieces and return how many of the item are left at the place.

        Raises Refused, changing nothing, if the place holds fewer.
        """
        have = self._pieces[item][place]
        if have < count:
            raise Refused("not-enough", have=have)
        return self._change(item, place, -count)

    def move_all(self, source, target):
        """Bring all pieces at source to target, which is another place.

        Return (item, count) for each item moved, by name. Raises Refused,
        changing nothing, if not all of them fit into the target.
        """
        held = self.items_at(source)
        # Checked for all together: the room told is that before any move.
        self._require_room(target, self._count_at(source))
        for item, count in held:
            self.take(item, source, count)
            self.add(item, target, count)
        return held

    def _count_at(self, place):
        """Return how many pieces, all items together, are at the place."""
        return sum(count for _, count in self.items_at(place))

    def _require_room(self, place, count):
        """Raise Refused if count more pieces do not fit into the place."""
        limit = self._limits[place]
        if not limit:
            return
        room = max(limit - self._count_at(place), 0)
        if count > room:
            raise Refused("place-full", room=room)

    def _change(self, item, place, difference):
        """Change the count of the item at the place and return the new one."""
        places = self._pieces[item]
        self._history.write(places, place, places[place] + difference)
        return places[place]

    def require(self, item, count):
        """Raise Refused if all places together hold fewer than count."""
        have = self.total(item)
        if have < count:
            raise Refused("not-enough", item=item, have=have)

    def take_from_places(self, item, count):
        """Remove pieces, emptying one place after the other.

        The place holding the fewest pieces of the item comes first, places
        holding equally many in name order.
        All places together must hold at least count, which is positive.
        Return (place, taken) for each place taken from, in that order.
        """
        taken = []
        for place, have in self._smallest_first(item):
            part = min(have, count)
            self.take(item, place, part)
            taken.append((place, part))
            count -= part
            if not count:
                break
        return taken

    def _smallest_first(self, item):
        """Return (place, count) as places_of does, but fewest pieces first."""
        # The sort is stable: equal counts stay in name order.
        return sorted(self.places_of(item), key=lambda held: held[1])

    def total(self, item):
        """Return how many of the item all places hold together."""
        return sum(self._pieces.get(item, {}).values())

    def places_of(self, item):
        """Return (place, count) for each place holding the item, by name."""
        places = self._pieces.get(item, {})
        return sorted((place, count) for place, count in places.items() if count)

    def items_at(self, place):
        """Return (item, count) for each item held at the place, by name."""
        return sorted(
            (item, places[place])
            for item, places in self._pieces.items() if places[place])

    def totals(self):
        """Return (item, total) for each item held anywhere, by name."""
        totals = ((item, self.total(item)) for item in self._pieces)
        return sorted((item, total) for item, total in totals if total)
