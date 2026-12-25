"""What a text of recipes is made of."""
from dataclasses import dataclass, field
from fractions import Fraction

from names import Name

# The key of the information line that gives the number of servings.
SERVES = "serves"


@dataclass
class Ingredient:
    name: Name
    amount: Fraction = None
    unit: str = None
    optional: bool = False


@dataclass
class Reference(Ingredient):
    """An ingredient that is another recipe.

    name is the title as written in this line, amount the number of servings;
    there is no unit. recipe is that recipe, set once the whole text is read.
    """

    recipe: "Recipe" = field(default=None, compare=False, repr=False)


@dataclass
class Recipe:
    title: Name
    ingredients: list = field(default_factory=list)
    steps: list = field(default_factory=list)
    # Maps keys to values, in the order of the text.
    information: dict = field(default_factory=dict)
    # The number of the title line: recipes are in the order of these.
    line: int = field(default=0, compare=False)


@dataclass
class Book:
    """All that a text holds: the recipes and the ingredients at home."""

    recipes: list
    at_home: list
