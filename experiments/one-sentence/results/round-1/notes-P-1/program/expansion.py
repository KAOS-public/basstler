"""What recipes need, with the recipes inside them replaced by their ingredients."""

from collections import Counter

from scaling import scale_ingredient
from walking import walk


def expanded_ingredients(recipes, with_optional=True, times=None):
    """Return the ingredients that the recipes need, none of which is a recipe.

    They are in the order in which they first stand once every line that names a
    recipe is replaced. A line that is reached several times is returned once,
    with its amounts added up. Optional lines, and all that they bring, are left
    out unless with_optional is true. times says by the id of each of the recipes
    how many times it is needed by itself; if it is None, each is needed once.
    """

    def lines_of(recipe):
        return [
            (line, line.recipe)
            for line in recipe.ingredients
            if with_optional or not line.optional
        ]

    seen = set()
    needed = []
    finished = []
    for root in recipes:
        for recipe, line in walk(root, lines_of, seen):
            if line is None:
                finished.append(recipe)
            elif line.recipe is None:
                needed.append((recipe, line))
    # Backwards, every recipe comes before all that it uses.
    if times is None:
        times = {id(recipe): 1 for recipe in recipes}
    factors = _factors(times, reversed(finished), lines_of)
    return [scale_ingredient(line, factors[id(recipe)]) for recipe, line in needed]


def _factors(times, users_first, lines_of):
    """Return by the id of each recipe how many times it is needed."""
    # What a recipe is needed by itself counts also if another one uses it.
    factors = Counter(times)
    for recipe in users_first:
        for line, used in lines_of(recipe):
            if used is not None:
                servings = factors[id(recipe)] * line.amount
                factors[id(used)] += servings / used.information["serves"]
    return factors
