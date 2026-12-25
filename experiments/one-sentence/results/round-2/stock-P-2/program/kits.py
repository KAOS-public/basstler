"""The recipes of the kits: what one piece of a kit consists of."""


class Recipes:
    def __init__(self, history):
        self._recipes = {}
        # Whatever is kept must be written through this, so it can be undone.
        self._history = history

    def set(self, kit, parts):
        """Give the kit these (item, count) parts, in place of any it had."""
        self._history.write(self._recipes, kit, tuple(parts))

    def of(self, kit):
        """Return the (item, count) parts of the kit, or None without a recipe."""
        return self._recipes.get(kit)
