"""Expansion: the ingredients of the recipes that stand inside other recipes."""

from dataclasses import replace
from fractions import Fraction

from recipes import SERVES, RecipeLine
from scaling import scale_ingredient


def expand(ingredients):
    """Yield the ingredients, with each RecipeLine replaced by what it brings.

    That is, at any depth, the ingredients of its recipe, calculated for the
    servings the line needs, and all optional if the line is.
    """
    # What is still to come, the next one last, each with the factor for its
    # amount and whether a line that brought it is optional. A stack instead of
    # calls, so that recipes may stand inside each other at any depth.
    pending = _in_reverse(ingredients, 1, False)
    while pending:
        ingredient, factor, optional = pending.pop()
        optional = optional or ingredient.optional
        if isinstance(ingredient, RecipeLine):
            servings = ingredient.amount * factor
            inner = Fraction(servings, ingredient.recipe.information[SERVES])
            pending += _in_reverse(ingredient.recipe.ingredients, inner, optional)
        else:
            yield replace(scale_ingredient(ingredient, factor), optional=optional)


def _in_reverse(ingredients, factor, optional):
    return [(each, factor, optional) for each in reversed(ingredients)]
