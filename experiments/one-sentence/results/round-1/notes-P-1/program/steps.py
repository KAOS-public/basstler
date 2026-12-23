"""Steps, which can name ingredients of their recipe in braces."""

import re

from amounts import format_amount
from names import name_key

# From a "{" to the next "}", with the name between them.
_PLACEHOLDER = re.compile(r"\{([^}]*)\}")


def printed_steps(recipe):
    """Return the steps as printed; every name in braces must be an ingredient."""
    ingredients = _first_by_key(recipe.ingredients)

    def words(placeholder):
        return _amount_unit_name(ingredients[name_key(placeholder[1])])

    return [_replace_placeholders(step, words) for step in recipe.steps]


def unknown_ingredient_lines(step_lines, wrong_ingredients):
    """Return (number, message) for every step line that names no ingredient.

    step_lines has (number, recipe, step) for every step line. The ingredients
    of wrong lines, given as wrong_ingredients, cannot be named.
    """
    wrong_ids = {id(ingredient) for ingredient in wrong_ingredients}
    # By the id of a recipe, so that its ingredients are gathered only once.
    known = {}
    wrong_lines = []
    for number, recipe, step in step_lines:
        if id(recipe) not in known:
            right = [item for item in recipe.ingredients if id(item) not in wrong_ids]
            known[id(recipe)] = _first_by_key(right).keys()
        if not _named_keys(step) <= known[id(recipe)]:
            wrong_lines.append((number, "unknown ingredient"))
    return wrong_lines


def _first_by_key(ingredients):
    """Return by name key the first of the ingredients that has the name."""
    first = {}
    for ingredient in ingredients:
        first.setdefault(name_key(ingredient.name), ingredient)
    return first


def _named_keys(step):
    paired, _ = _split_after_pairs(step)
    return {name_key(name) for name in _PLACEHOLDER.findall(paired)}


def _replace_placeholders(step, replacement):
    paired, rest = _split_after_pairs(step)
    return _PLACEHOLDER.sub(replacement, paired) + rest


def _split_after_pairs(step):
    """Split the step behind its last "}", after which no pair can start."""
    # Searching there all the same would take very long with many "{".
    head, brace, tail = step.rpartition("}")
    return head + brace, tail


def _amount_unit_name(ingredient):
    amount = None if ingredient.amount is None else format_amount(ingredient.amount)
    words = (amount, ingredient.unit, ingredient.name)
    return " ".join(word for word in words if word is not None)
