"""Planning: chosen recipes, each calculated for the wanted servings."""

from errors import CannotError
from scaling import require_serves, scale_recipes


def plan_recipes(recipes, requests, all_recipes):
    """Return those of the recipes that are requested, scaled, in text order.

    Takes a (title, servings) pair for each request; the servings of a title
    add up. Each title is looked up in all_recipes, of which recipes are a part.
    Raises CannotError for the first request whose recipe does not exist or does
    not say what it serves.
    """
    wanted = _add_servings(requests, all_recipes)
    return [
        scaled
        for recipe in recipes
        if recipe.title in wanted
        for scaled in scale_recipes([recipe], wanted[recipe.title])
    ]


def _add_servings(requests, all_recipes):
    """Return a dict from each requested title to the sum of its servings."""
    titled = {recipe.title: recipe for recipe in all_recipes}
    wanted = {}
    for title, servings in requests:
        if title not in titled:
            raise CannotError(f"no recipe {title}")
        require_serves(titled[title])
        wanted[title] = wanted.get(title, 0) + servings
    return wanted
