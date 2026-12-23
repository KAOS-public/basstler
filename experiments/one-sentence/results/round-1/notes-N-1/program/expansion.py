"""What recipes need, with every recipe inside a recipe replaced by its ingredients."""

from collections import Counter
from dataclasses import replace
from fractions import Fraction
from graphlib import TopologicalSorter

from recipes import SERVES, Reference


def multiplied(ingredient, factor):
    """The ingredient with its amount, if it has one, times the factor."""
    if ingredient.amount is None:
        return ingredient
    return replace(ingredient, amount=ingredient.amount * factor)


def once(recipes):
    """The portions for making each of the recipes once, as it is written."""
    return [(recipe, Fraction(1)) for recipe in recipes]


def gathered_ingredients(portions):
    """The ingredients that the portions need, in text order, without references.

    A portion is a recipe and the factor for its amounts; the factors of a recipe
    that has several portions are added.
    A line that is needed several times appears once with the sum of its amounts,
    or twice: once as optional and once as needed.
    """
    order = _users_first([recipe for recipe, _ in portions])
    # For each recipe, how many times it is needed, apart by being optional.
    needs = {id(recipe): Counter() for recipe in order}
    for recipe, factor in portions:
        needs[id(recipe)][False] += factor
    found = []
    # A recipe comes after all that use it, so its needs are complete.
    for recipe in order:
        for optional, factor in needs[id(recipe)].items():
            for item in recipe.ingredients:
                all_optional = optional or item.optional
                if isinstance(item, Reference):
                    share = item.amount / item.recipe.information[SERVES]
                    needs[id(item.recipe)][all_optional] += factor * share
                else:
                    brought = multiplied(item, factor)
                    found.append(replace(brought, optional=all_optional))
    return sorted(found, key=lambda item: item.line)


def _users_first(recipes):
    """The recipes and all they use, each before the ones it uses."""
    found, sorter = {}, TopologicalSorter()
    pending = list(recipes)
    while pending:
        recipe = pending.pop()
        if id(recipe) in found:
            continue
        found[id(recipe)] = recipe
        sorter.add(id(recipe))
        for used in recipe.used_recipes:
            sorter.add(id(used), id(recipe))
            pending.append(used)
    return [found[key] for key in sorter.static_order()]
