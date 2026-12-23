"""Steps: how they name ingredients in braces and how they are printed."""

import re

from amounts import format_amount
from names import Name

# From a "{" to the next "}"; what stands between them is the name.
_IN_BRACES = re.compile(r"\{([^}]*)\}")


def named_ingredients(step):
    """The names that the step has in braces."""
    return [Name(written) for written in _IN_BRACES.findall(step)]


def filled_in(step, ingredients):
    """The step with amount, unit and name in place of each pair of braces.

    Each name in braces has to be the name of one of the ingredients; the first
    with that name counts.
    """
    first = {}
    for item in ingredients:
        first.setdefault(item.name, item)
    return _IN_BRACES.sub(lambda match: _words(first[Name(match[1])]), step)


def _words(ingredient):
    """What stands in a step for the ingredient."""
    amount = ingredient.amount
    written = None if amount is None else format_amount(amount)
    parts = [written, ingredient.unit, str(ingredient.name)]
    return " ".join(part for part in parts if part)
