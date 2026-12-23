"""Recipes calculated for another number of servings."""

from dataclasses import replace
from fractions import Fraction


def scale_recipe(recipe, servings):
    """Return the recipe for that many servings; it must say how many it serves."""
    factor = Fraction(servings, recipe.information["serves"])
    ingredients = [
        scale_ingredient(ingredient, factor) for ingredient in recipe.ingredients
    ]
    # Replacing a value keeps the order of the information lines.
    information = {**recipe.information, "serves": servings}
    return replace(recipe, ingredients=ingredients, information=information)


def scale_ingredient(ingredient, factor):
    """Return the ingredient with its amount, if it has one, times the factor."""
    if ingredient.amount is None:
        return ingredient
    return replace(ingredient, amount=ingredient.amount * factor)
