"""The recipes of the kits, kept in memory."""
from name_values import NameValues
from refusal import Refusal


class OwnPart(Refusal):
    """A kit is to be one of its own parts."""

    error = "own-part"


class NoRecipe(Refusal):
    """Nothing says what the kit consists of."""

    error = "no-recipe"


class Recipes(NameValues):
    """What one of each kit consists of, as {item: count} in the parts' order."""

    def set(self, kit, parts):
        """Replace the kit's recipe. Raise OwnPart if it names the kit."""
        if kit in parts:
            raise OwnPart
        super().set(kit, parts)

    def find(self, kit):
        """Return the parts of the kit. Raise NoRecipe if it has no recipe."""
        parts = self.get(kit)
        if not parts:
            raise NoRecipe
        return parts
