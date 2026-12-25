"""Steps: the names in braces, which stand for ingredients of the recipe."""

import re

from amounts import format_amount
from names import Name

# A "{", the name and the next "}".
_BRACED = re.compile(r"\{([^}]*)\}")


def knows_all_names(text, ingredients):
    """Return whether each name in braces is that of one of the ingredients."""
    named = _by_name(ingredients)
    return all(Name(written) in named for written in _BRACED.findall(text))


def filled_steps(recipe):
    """Return the texts of the steps as they are printed.

    Every name in braces must be that of an ingredient of the recipe.
    """
    named = _by_name(recipe.ingredients)
    return [
        _BRACED.sub(lambda braced: _words(named[Name(braced[1])]), step.text)
        for step in recipe.steps
    ]


def _by_name(ingredients):
    """Return a dict from each name to the first ingredient that has it."""
    named = {}
    for ingredient in ingredients:
        named.setdefault(ingredient.plain_name, ingredient)
    return named


def _words(ingredient):
    """Return what replaces the braces: amount, unit and name, as far as given."""
    amount = ingredient.amount
    written = None if amount is None else format_amount(amount)
    return " ".join(filter(None, (written, ingredient.unit, ingredient.plain_name)))
