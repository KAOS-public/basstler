"""How many pieces fit into a place, all items together, kept in memory."""

from stock import Refused


class Limits:
    def __init__(self, history):
        self._history = history
        self._limits = {}  # place -> pieces; None for no limit

    def set(self, place, count):
        """Set how many pieces fit into the place from now on."""
        self._history.write(self._limits, place, count)

    def remove(self, place):
        """Let the place hold any number of pieces again."""
        self._history.write(self._limits, place, None)

    def require_room(self, place, held, count):
        """Refuse to put count more pieces into a place that holds held."""
        limit = self._limits.get(place)
        if limit is not None and held + count > limit:
            raise Refused("place-full", room=max(limit - held, 0))
