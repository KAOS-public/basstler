"""Recipes calculated for another number of servings."""
from dataclasses import replace
from fractions import Fraction

from errors import CannotError
from recipes import SERVES


def scale_recipe(recipe, servings):
    """Return the recipe for that many servings, or raise CannotError."""
    factor = servings_factor(recipe, servings)
    return replace(
        recipe,
        ingredients=[scale_ingredient(one, factor) for one in recipe.ingredients],
        # A key that is already there keeps its place among the lines.
        information={**recipe.information, SERVES: servings},
    )


def servings_factor(recipe, servings):
    """Return what to multiply the amounts by for that many servings.

    Raise CannotError if the recipe does not say how many it serves.
    """
    if SERVES not in recipe.information:
        raise CannotError(f"no serves in {recipe.title}")
    return Fraction(servings, recipe.information[SERVES])


def scale_ingredient(ingredient, factor):
    if ingredient.amount is None:
        return ingredient
    return replace(ingredient, amount=ingredient.amount * factor)
