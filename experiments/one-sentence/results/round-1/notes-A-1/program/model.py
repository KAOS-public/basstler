"""What recipes are made of."""

from dataclasses import dataclass, field
from fractions import Fraction
from typing import ClassVar

SERVES = "serves"


@dataclass
class Ingredient:
    # Printed in front of the name, and the key of the name in JSON.
    mark: ClassVar[str] = ""
    json_key: ClassVar[str] = "name"

    name: str
    amount: Fraction | None = None
    unit: str | None = None
    optional: bool = False


@dataclass
class Recipe:
    title: str
    information: dict = field(default_factory=dict)  # by key, in text order
    ingredients: list = field(default_factory=list)
    steps: list = field(default_factory=list)


@dataclass
class SubRecipe(Ingredient):
    """An ingredient that is another recipe: its title and needed servings."""

    mark: ClassVar[str] = "@"
    json_key: ClassVar[str] = "recipe"

    # The recipe of that title, set once the whole text has been read.
    recipe: Recipe | None = field(default=None, repr=False, compare=False)
