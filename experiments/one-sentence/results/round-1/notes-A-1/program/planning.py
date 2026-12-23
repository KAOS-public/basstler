"""Planning: chosen recipes, each for the servings wanted."""

from collections import Counter
from fractions import Fraction

from model import Recipe, SubRecipe
from names import name_key
from scaling import require_serves
from selection import select_recipes


def plan_recipe(recipes, wanted):
    """Return one recipe made of all that is wanted, or raise CannotError.

    Wanted are pairs of a title and servings. Each of these recipes is one
    line of the returned recipe, however often it is named.
    """
    servings = Counter()
    for title, number in wanted:
        [recipe] = select_recipes(recipes, title)
        require_serves(recipe)
        servings[name_key(recipe.title)] += number
    # In text order, which decides how a name is spelled.
    lines = [
        # A Fraction, so that scaling stays exact.
        SubRecipe(recipe.title, Fraction(servings[key]), recipe=recipe)
        for recipe in recipes
        if (key := name_key(recipe.title)) in servings
    ]
    # It is never printed, so it needs no title.
    return Recipe("", ingredients=lines)
