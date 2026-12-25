"""The pieces of each item at each storage place, kept in memory."""
from functools import partial

from refusal import Refusal


class NotEnough(Refusal):
    """There are fewer pieces of an item than wanted.

    `have` says how many there are where they were wanted from.
    """

    error = "not-enough"


class Stock:
    def __init__(self, history, limits):
        self._counts = {}  # item -> {place: count}
        self._history = history
        self._limits = limits

    def add(self, item, place, count):
        """Put pieces in and return how many of the item are now at the place.

        Raise PlaceFull, changing nothing, if they do not all fit.
        """
        self._limits.check_room(place, self._held_at(place), count)
        return self._change(item, place, count)

    def _held_at(self, place):
        """Return how many pieces, all items together, are at the place."""
        return sum(places.get(place, 0) for places in self._counts.values())

    def _change(self, item, place, difference):
        """Alter the count of the item at the place and return the new one."""
        places = self._counts.setdefault(item, {})
        before = places.get(place, 0)
        self._history.note(partial(places.__setitem__, place, before))
        places[place] = before + difference
        return places[place]

    def count_at(self, item, place):
        """Return how many of the item are at the place."""
        return self._counts.get(item, {}).get(place, 0)

    def total(self, item):
        """Return how many of the item are in all places."""
        return sum(self._counts.get(item, {}).values())

    def remove(self, item, place, count):
        """Remove pieces and return how many of the item are left at the place.

        Raise NotEnough, changing nothing, if the place holds fewer.
        """
        have = self.count_at(item, place)
        if have < count:
            raise NotEnough(have=have)
        return self._change(item, place, -count)

    def move_all(self, source, target):
        """Bring everything at the source to the target, another place.

        Return (item, count) for each item moved, by name. Raise PlaceFull,
        changing nothing, if they do not all fit.
        """
        items = self.items_at(source)
        # Nothing to bring is no refusal, even if the target is over its limit.
        if items:
            self._limits.check_room(target, self._held_at(target),
                                    self._held_at(source))
        for item, count in items:
            self._change(item, source, -count)
            self._change(item, target, count)
        return items

    def remove_across_places(self, item, count):
        """Remove pieces and return (place, pieces taken there) for each place.

        The places are gone through from the fewest pieces of the item to the
        most, each emptied before the next is used. Raise NotEnough, changing nothing, if all together hold fewer.
        """
        places = self._places_smallest_first(item)
        have = sum(held for _, held in places)
        if have < count:
            raise NotEnough(item=item, have=have)
        taken = []
        for place, held in places:
            pieces = min(held, count)
            self.remove(item, place, pieces)
            taken.append((place, pieces))
            count -= pieces
            if not count:
                break
        return taken

    def places_of(self, item):
        """Return (place, count) for each place holding the item, by name."""
        places = self._counts.get(item, {})
        return sorted((place, count) for place, count in places.items() if count)

    def _places_smallest_first(self, item):
        """Return (place, count) as places_of does, but the fewest first."""
        # The sort is stable, so places holding equally many stay by name.
        return sorted(self.places_of(item), key=lambda entry: entry[1])

    def items_at(self, place):
        """Return (item, count) for each item held at the place, by name."""
        return sorted((item, places[place])
                      for item, places in self._counts.items()
                      if places.get(place))

    def totals(self):
        """Return (item, pieces in all places) for each item held, by name."""
        totals = ((item, self.total(item)) for item in self._counts)
        return sorted((item, total) for item, total in totals if total)
