"""Linking: finds the recipe meant by each ingredient that is a recipe.

This needs the whole text, as that recipe may stand below the line.
"""

from typing import NamedTuple

from errors import RecipeError
from model import SERVES, Recipe, SubRecipe
from names import name_key


class SubRecipeLine(NamedTuple):
    number: int
    container: Recipe
    ingredient: SubRecipe


def link_recipes(recipes, lines):
    """Link each line to its recipe, and return the errors of wrong lines."""
    titled = {}
    for recipe in recipes:
        titled.setdefault(name_key(recipe.title), recipe)
    errors = []
    for line in lines:
        try:
            line.ingredient.recipe = _find_recipe(titled, line)
        except RecipeError as error:
            errors.append(error)
    # Only now, as circles go through linked lines alone.
    return errors + _circle_errors(lines)


def _find_recipe(titled, line):
    recipe = titled.get(name_key(line.ingredient.name))
    if recipe is None:
        raise RecipeError(line.number, "unknown recipe")
    if SERVES not in recipe.information:
        raise RecipeError(line.number, f"no {SERVES}")
    return recipe


def _circle_errors(lines):
    return [
        RecipeError(line.number, "circular recipe")
        for line in lines
        if line.ingredient.recipe and _leads_to(line.ingredient.recipe, line.container)
    ]


def _leads_to(start, goal):
    """Tell whether start is the goal or contains it, at any depth."""
    pending, seen = [start], set()
    while pending:
        recipe = pending.pop()
        if recipe is goal:
            return True
        if id(recipe) not in seen:
            seen.add(id(recipe))
            pending.extend(_linked_recipes(recipe))
    return False


def _linked_recipes(recipe):
    return [
        each.recipe
        for each in recipe.ingredients
        if isinstance(each, SubRecipe) and each.recipe
    ]
