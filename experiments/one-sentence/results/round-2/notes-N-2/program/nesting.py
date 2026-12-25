"""Recipes inside recipes: their lines are checked, linked and replaced.

Titles stand for recipes in the graphs here. Nothing is recursive, so recipes
may be nested to any depth.
"""
from fractions import Fraction

from errors import RecipeError
from model import SERVES, Reference
from scaling import scale_ingredient

# No node: None is one, the user with a wrong title line.
_NONE = object()


def link_references(recipes, references):
    """Set the recipe of every reference and return the errors of the wrong ones.

    references holds (line number, recipe it stands in, reference) for every
    reference line that has the right form. A recipe with a wrong title line has
    the title None.
    """
    titled = {recipe.title: recipe for recipe in recipes if recipe.title is not None}
    errors, sound = [], []
    for number, recipe, reference in references:
        reference.recipe = titled.get(reference.name)
        fault = _fault(reference)
        if fault:
            errors.append(RecipeError(number, fault))
        else:
            sound.append((number, recipe.title, reference.recipe.title))
    return errors + _circle_errors(sound)


def needed_ingredients(recipes, with_optional, times_wanted=None):
    """Return what the recipes need, with the recipes inside them replaced.

    times_wanted maps the title of each of the recipes to how often it is wanted;
    without it, each is wanted once. The ingredients are in the order of the
    text, their amounts multiplied by how often their recipe is needed. Without
    with_optional, optional lines are left out, and with them all that they would bring.
    """
    found = {recipe.title: recipe for recipe in recipes}

    def counted(title):
        lines = found[title].ingredients
        return [one for one in lines if with_optional or not one.optional]

    def used_titles(title):
        for one in counted(title):
            if isinstance(one, Reference):
                found.setdefault(one.recipe.title, one.recipe)
                yield one.recipe.title

    order = _finishing_order(list(found), used_titles, set())
    if times_wanted is None:
        times_wanted = {recipe.title: Fraction(1) for recipe in recipes}
    times = _times_needed(times_wanted, reversed(order), counted)
    return [
        scale_ingredient(one, times[recipe.title])
        for recipe in sorted(found.values(), key=lambda recipe: recipe.line)
        for one in counted(recipe.title)
        if not isinstance(one, Reference)
    ]


def _times_needed(times_wanted, users_first, counted):
    """Map titles to how often the recipe is needed: as wanted, and inside others.

    users_first has every title before those of the recipes it uses.
    """
    times = dict(times_wanted)
    for title in users_first:
        for one in counted(title):
            if isinstance(one, Reference):
                used = one.recipe
                share = one.amount / used.information[SERVES]
                times[used.title] = times.get(used.title, 0) + times[title] * share
    return times


def _fault(reference):
    """Return what is wrong with a reference on its own, or None."""
    if reference.recipe is None:
        return "unknown recipe"
    if SERVES not in reference.recipe.information:
        return "no serves"
    return None


def _circle_errors(sound):
    """Return the errors of the references that are on a circle.

    sound holds (line number, title of the user, title of the used recipe). The
    user is None if its title line is wrong: nothing leads back to such a recipe.
    """
    uses, used_by = {}, {}
    for _, user, used in sound:
        uses.setdefault(user, []).append(used)
        used_by.setdefault(used, []).append(user)
    circle_of = _circles(uses, used_by)
    return [
        RecipeError(number, "circular recipe")
        for number, user, used in sound
        if circle_of.get(user) == circle_of[used]
    ]


def _circles(uses, used_by):
    """Map every title to one title shared by all that lead to each other.

    These are the strongly connected components, found as Kosaraju does.
    """
    order = _finishing_order(uses, lambda title: uses.get(title, ()), set())
    circle_of, seen = {}, set()
    for first in reversed(order):
        for title in _finishing_order([first], lambda one: used_by.get(one, ()), seen):
            circle_of[title] = first
    return circle_of


def _finishing_order(starts, successors, seen):
    """Search depth first and return the nodes in the order they are finished.

    Nodes in seen are passed over; all that are visited are added to it.
    """
    order, path = [], []

    def enter(node):
        seen.add(node)
        path.append((node, iter(successors(node))))

    for start in starts:
        if start not in seen:
            enter(start)
        while path:
            node, rest = path[-1]
            following = next((one for one in rest if one not in seen), _NONE)
            if following is not _NONE:
                enter(following)
            else:
                path.pop()
                order.append(node)
    return order
