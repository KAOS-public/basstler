"""Scaling: recipes calculated for another number of servings."""

from dataclasses import replace
from fractions import Fraction

from errors import CannotError
from model import SERVES


def scale_recipes(recipes, servings):
    """Return the recipes for that many servings, or raise CannotError."""
    return [_scale_recipe(recipe, servings) for recipe in recipes]


def _scale_recipe(recipe, servings):
    require_serves(recipe)
    factor = Fraction(servings, recipe.information[SERVES])
    return replace(
        recipe,
        information={**recipe.information, SERVES: servings},
        ingredients=[scale_ingredient(each, factor) for each in recipe.ingredients],
    )


def require_serves(recipe):
    """Raise CannotError if the recipe does not tell its servings."""
    if SERVES not in recipe.information:
        raise CannotError(f"no {SERVES} in {recipe.title}")


def scale_ingredient(ingredient, factor):
    if ingredient.amount is None:
        return ingredient
    return replace(ingredient, amount=ingredient.amount * factor)
