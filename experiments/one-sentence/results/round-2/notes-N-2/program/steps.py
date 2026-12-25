"""Steps, which can name ingredients of their recipe in braces."""
import re

from amounts import format_amount
from names import Name

# From a "{" to the next "}"; the group is the name between them.
_PLACEHOLDER = re.compile(r"\{([^}]*)\}")


def named_in(step):
    """Return the names that the step has in braces."""
    return [Name(written) for written in _PLACEHOLDER.findall(step)]


def filled_steps(recipe):
    """Return the steps as they are printed: ingredients in place of the braces.

    Every name in braces must be that of an ingredient of the recipe.
    """
    first = {}
    for ingredient in recipe.ingredients:
        first.setdefault(ingredient.name, ingredient)

    def words(match):
        return _in_words(first[Name(match[1])])

    return [_PLACEHOLDER.sub(words, step) for step in recipe.steps]


def format_measure(ingredient):
    """Return the amount and unit as printed, empty for one without an amount."""
    if ingredient.amount is None:
        return ""
    parts = [format_amount(ingredient.amount), ingredient.unit]
    return " ".join(filter(None, parts))


def _in_words(ingredient):
    """Return amount, unit and name, as far as given, as they stand in a step."""
    parts = [format_measure(ingredient), str(ingredient.name)]
    return " ".join(filter(None, parts))
