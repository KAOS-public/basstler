"""The recipes of the kits, kept in memory."""

from refusal import Refused


class Kits:
    def __init__(self, history):
        self._recipes = {}  # kit -> Counter of item -> count for one kit
        self._history = history

    def set_recipe(self, kit, parts):
        """Keep what one kit consists of, replacing any earlier recipe."""
        self._history.write(self._recipes, kit, parts)

    def parts_of(self, kit):
        """Return item -> count for one kit, in the order of the recipe.

        Raises Refused if the kit has no recipe.
        """
        if kit not in self._recipes:
            raise Refused("no-recipe")
        return self._recipes[kit]
