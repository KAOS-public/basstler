"""Steps: the ingredients that they name in braces, and how they are printed."""

import re

from amounts import format_amount
from names import name_key

# A name goes from an opening brace to the next closing one.
REFERENCE = re.compile(r"\{([^}]*)\}")
REFERENCE_END = "}"


def referred_names(step):
    """Return the names that a step has in braces, in its order."""
    return REFERENCE.findall(split_after_references(step)[0])


def filled_steps(recipe):
    """Return the steps of a right recipe as they are printed."""
    ingredients = ingredients_by_key(recipe.ingredients)
    return [filled_step(step, ingredients) for step in recipe.steps]


def filled_step(step, ingredients):
    """Put in place of each name in braces what its ingredient says."""
    head, tail = split_after_references(step)

    def words(found):
        return ingredient_words(ingredients[name_key(found[1])])

    return REFERENCE.sub(words, head) + tail


def split_after_references(step):
    """Split after the last closing brace, as no name can stand beyond it.

    This keeps the search from looking for an end over and over again where
    there are many opening braces without one.
    """
    head, end, tail = step.rpartition(REFERENCE_END)
    return head + end, tail


def ingredients_by_key(ingredients):
    """Map the key of each name to the first ingredient that has it."""
    by_key = {}
    for ingredient in ingredients:
        by_key.setdefault(name_key(ingredient.name), ingredient)
    return by_key


def ingredient_words(ingredient):
    """Write an ingredient as a step says it: amount, unit and name."""
    amount = ingredient.amount
    number = None if amount is None else format_amount(amount)
    words = (number, ingredient.unit, ingredient.name)
    return " ".join(word for word in words if word)
