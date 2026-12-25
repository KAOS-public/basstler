"""Scaling: the recipes calculated for another number of servings."""

from dataclasses import replace
from fractions import Fraction

from errors import CannotError
from recipes import SERVES


def scale_recipes(recipes, servings):
    """Return the recipes with all amounts calculated for the servings.

    Raises CannotError for the first recipe that does not say what it serves.
    """
    return [_scale_recipe(recipe, servings) for recipe in recipes]


def require_serves(recipe):
    """Raise CannotError if the recipe does not say what it serves."""
    if SERVES not in recipe.information:
        raise CannotError(f"no serves in {recipe.title}")


def _scale_recipe(recipe, servings):
    require_serves(recipe)
    factor = Fraction(servings, recipe.information[SERVES])
    return replace(
        recipe,
        information={**recipe.information, SERVES: servings},
        ingredients=[scale_ingredient(each, factor) for each in recipe.ingredients],
    )


def scale_ingredient(ingredient, factor):
    """Return the ingredient with its amount, if any, times the factor."""
    if ingredient.amount is None:
        return ingredient
    return replace(ingredient, amount=ingredient.amount * factor)
