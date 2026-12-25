"""Recipes calculated for another number of servings."""

from dataclasses import replace
from fractions import Fraction

from recipes import SERVES_KEY


def first_without_serves(recipes):
    """Return the first recipe that does not say what it serves, or None."""
    return next((r for r in recipes if SERVES_KEY not in r.info), None)


def scaled_recipe(recipe, servings):
    """Return the recipe, which has a serves line, for so many servings."""
    factor = serving_factor(recipe, servings)
    return replace(
        recipe,
        info={**recipe.info, SERVES_KEY: servings},
        ingredients=[scaled_ingredient(i, factor) for i in recipe.ingredients],
    )


def serving_factor(recipe, servings):
    """Return what turns the amounts of a recipe into those for servings.

    The recipe must have a serves line.
    """
    return Fraction(servings, recipe.info[SERVES_KEY])


def scaled_ingredient(ingredient, factor):
    if ingredient.amount is None:
        return ingredient
    return replace(ingredient, amount=ingredient.amount * factor)
