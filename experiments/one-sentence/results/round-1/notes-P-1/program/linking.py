"""Links the ingredient lines that name a recipe with that recipe."""

from typing import NamedTuple

from names import name_key
from walking import walk


class Reference(NamedTuple):
    """An ingredient line that names a recipe."""

    number: int
    # The recipe that the line stands in, and what has been read of the line.
    recipe: object
    ingredient: object


def link(references, book):
    """Set the recipe of every reference; return (number, message) if wrong.

    book has the recipes by the keys of their titles.
    """
    wrong_lines = []
    linked = []
    for reference in references:
        target = book.get(name_key(reference.ingredient.name))
        fault = _fault_of_target(target)
        if fault:
            wrong_lines.append((reference.number, fault))
        else:
            reference.ingredient.recipe = target
            linked.append(reference)
    # Only now is it known which lines can close a circle.
    return wrong_lines + _circular_lines(linked, book.values())


def _fault_of_target(target):
    if target is None:
        return "unknown recipe"
    if "serves" not in target.information:
        return "no serves"
    return None


def _circular_lines(linked, recipes):
    circles = _circles(recipes)
    # A recipe that is not in the book is on no circle: nothing leads to it.
    return [
        (number, "circular recipe")
        for number, recipe, ingredient in linked
        if circles.get(id(recipe)) == circles[id(ingredient.recipe)]
    ]


def _circles(recipes):
    """Return by the id of each recipe a mark of its circle.

    Two recipes have the same mark exactly if each leads to the other. This is
    Kosaraju's algorithm for strongly connected components.
    """
    finished, users = _finishing_order(recipes)
    seen = set()
    marks = {}
    for root in reversed(finished):
        for recipe, _ in walk(root, lambda used: users.get(id(used), []), seen):
            marks[id(recipe)] = id(root)
    return marks


def _finishing_order(recipes):
    """Return the recipes, each after all that it leads to unless on a circle.

    Also return by the id of a recipe the pairs that lead back to its users.
    """
    seen = set()
    finished = []
    users = {}
    for root in recipes:
        for recipe, line in walk(root, _lines_of, seen):
            if line is None:
                finished.append(recipe)
            elif line.recipe is not None:
                users.setdefault(id(line.recipe), []).append((recipe, recipe))
    return finished, users


def _lines_of(recipe):
    return [(line, line.recipe) for line in recipe.ingredients]
