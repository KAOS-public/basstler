"""What one kit of each kind consists of, kept in memory."""

from stock import Refused


class Kits:
    def __init__(self, history):
        self._history = history
        self._recipes = {}  # kit -> ((item, pieces in one kit), ...)

    def set_recipe(self, kit, parts):
        """Set the (item, count) parts of one kit from now on."""
        self._history.write(self._recipes, kit, parts)

    def parts_of(self, kit):
        """Return the (item, count) parts of the kit, or refuse it."""
        if kit not in self._recipes:
            raise Refused("no-recipe")
        return self._recipes[kit]
