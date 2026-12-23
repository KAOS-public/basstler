"""Steps: the ingredients named in braces, how they are checked and printed.

A step is kept as written. It is filled in only when printed, so that it
shows the amounts the recipe has then.
"""

import re
from typing import NamedTuple

from amounts import format_number
from errors import RecipeError
from model import Recipe
from names import name_key

# From a { to the next }, with the name in between.
_BRACES = re.compile(r"\{([^}]*)\}")


class StepLine(NamedTuple):
    number: int
    recipe: Recipe
    text: str


def filled_steps(recipe):
    """Return the steps of a right recipe as they are printed."""
    named = _by_name(recipe.ingredients)

    def fill(braces):
        return _inserted_text(named[name_key(braces[1])])

    return [_BRACES.sub(fill, step) for step in recipe.steps]


def step_errors(lines, wrong_ingredients):
    """Return the errors of the lines naming what their recipe does not have.

    The wrong ingredients, of lines found to be wrong, do not count.
    """
    wrong_ids = set(map(id, wrong_ingredients))
    known = {}  # the names of each recipe, by its id
    errors = []
    for line in lines:
        if id(line.recipe) not in known:
            right = [e for e in line.recipe.ingredients if id(e) not in wrong_ids]
            known[id(line.recipe)] = _by_name(right).keys()
        if not _named_keys(line.text) <= known[id(line.recipe)]:
            errors.append(RecipeError(line.number, "unknown ingredient"))
    return errors


def _named_keys(step):
    return {name_key(name) for name in _BRACES.findall(step)}


def _by_name(ingredients):
    """Return the first ingredient of each name, by the key of the name."""
    named = {}
    for ingredient in ingredients:
        named.setdefault(name_key(ingredient.name), ingredient)
    return named


def _inserted_text(ingredient):
    """Return amount, unit and name, as far as there are any."""
    amount = ingredient.amount
    written = None if amount is None else format_number(amount)
    return " ".join(filter(None, (written, ingredient.unit, ingredient.name)))
