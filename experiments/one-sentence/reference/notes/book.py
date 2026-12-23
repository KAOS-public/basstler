"""What a recipe text says: its recipes, their ingredients and what is at home."""

import re
from dataclasses import dataclass, field, replace
from fractions import Fraction

from quantities import Quantity
from steps import Step, reached

BRACES = re.compile(r"\{([^}]*)\}")


def tidy(name):
    """A name with single spaces between its words."""
    if not reached(Step.NAMES):
        return name.strip(" \t")
    return " ".join(re.split("[ \t]+", name.strip(" \t")))


def key_of(name):
    """What two spellings of the same name have in common."""
    return tidy(name).lower() if reached(Step.NAMES) else tidy(name)


@dataclass(frozen=True)
class Ingredient:
    """One line that names an ingredient, a used recipe or something at home."""

    line: int
    name: str
    quantity: Quantity | None = None
    optional: bool = False
    is_recipe: bool = False

    def times(self, factor):
        return replace(self, quantity=self.quantity and self.quantity.times(factor))

    def in_step(self):
        """How a step mentions the ingredient."""
        return f"{self.quantity} {self.name}" if self.quantity else self.name


@dataclass
class Recipe:
    """A recipe, filled line by line while the text is read."""

    title: str
    information: dict = field(default_factory=dict)
    """The values of the information lines by key, in the order of the text."""
    ingredients: list = field(default_factory=list)
    steps: list = field(default_factory=list)
    """Pairs of line number and text."""
    given_keys: set = field(default_factory=set)
    has_body: bool = False
    """Whether an ingredient or step line, right or wrong, was read."""

    @property
    def serves(self):
        return self.information.get("serves")

    def ingredient_named(self, name):
        """The first ingredient with this name, or nothing."""
        matching = (one for one in self.ingredients if key_of(one.name) == key_of(name))
        return next(matching, None)

    def step_texts(self):
        """The steps as they are printed."""
        if not reached(Step.BRACES):
            return [text for _, text in self.steps]
        return [
            BRACES.sub(lambda match: self.ingredient_named(match[1]).in_step(), text)
            for _, text in self.steps
        ]

    def scaled(self, servings):
        """The recipe calculated for this number of servings."""
        factor = Fraction(servings, self.serves)
        return replace(
            self,
            information={**self.information, "serves": servings},
            ingredients=[one.times(factor) for one in self.ingredients],
        )


@dataclass
class Book:
    """Everything a text says, and what is wrong with it."""

    recipes: list = field(default_factory=list)
    by_title: dict = field(default_factory=dict)
    stock: list = field(default_factory=list)
    errors: dict = field(default_factory=dict)
    """The message for each wrong line by its number."""

    def find(self, title):
        return self.by_title.get(key_of(title))

    def expanded(self, recipe, factor=Fraction(1), with_optional=True):
        """All ingredients of a recipe, with used recipes replaced by theirs."""
        for one in recipe.ingredients:
            if one.optional and not with_optional:
                continue
            if one.is_recipe:
                used = self.find(one.name)
                needed = factor * one.quantity.amount / used.serves
                yield from self.expanded(used, needed, with_optional)
            else:
                yield one.times(factor)
