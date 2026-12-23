"""The shopping list, what recipes need together, and the list of what is at home."""

from expansion import expanded_ingredients
from names import first_spellings, line_order, name_key
from recipes import Ingredient

# By the small unit of two that are added up together: the large one.
_LARGE_UNITS = {"g": "kg", "ml": "l"}
_SMALL_UNITS = {large: small for small, large in _LARGE_UNITS.items()}
# How many of the small unit make one of the large unit.
_SMALL_PER_LARGE = 1000


def shopping_list(recipes, with_optional=False, at_home=(), times=None):
    """Return one ingredient for every line of the list, in the order of the lines.

    Optional ingredients count only if with_optional is true. What is at home
    is not on the list. times is as for expanded_ingredients.
    """
    ingredients = expanded_ingredients(recipes, with_optional, times)
    spellings = first_spellings(ingredient.name for ingredient in ingredients)
    totals = _totals(ingredients)
    # An ingredient that has no amount anywhere gives a line with its name only,
    # unless any of it is at home.
    with_amount = {key for key, _ in totals}
    at_home_keys = {name_key(ingredient.name) for ingredient in at_home}
    bare_keys = spellings.keys() - with_amount - at_home_keys
    return _lines(spellings, _still_needed(totals, at_home), bare_keys)


def stock_list(at_home):
    """Return one ingredient for every line of what is at home, in their order.

    An ingredient that stands there without an amount has its name only.
    """
    spellings = first_spellings(ingredient.name for ingredient in at_home)
    endless = _keys_without_amount(at_home)
    totals = {
        (key, unit): amount
        for (key, unit), amount in _totals(at_home).items()
        if key not in endless
    }
    return _lines(spellings, totals, endless)


def _still_needed(totals, at_home):
    """Return the sums without what is at home, leaving out those used up."""
    endless = _keys_without_amount(at_home)
    stock = _totals(at_home)
    remaining = {
        (key, unit): amount - stock.get((key, unit), 0)
        for (key, unit), amount in totals.items()
        if key not in endless
    }
    return {kind: amount for kind, amount in remaining.items() if amount > 0}


def _keys_without_amount(ingredients):
    return {name_key(item.name) for item in ingredients if item.amount is None}


def _lines(spellings, totals, bare_keys):
    """Return the lines for the sums and for the keys that show their name only."""
    lines = [
        Ingredient(spellings[key], *_in_printed_unit(amount, unit))
        for (key, unit), amount in totals.items()
    ]
    lines.extend(Ingredient(spellings[key]) for key in bare_keys)
    return sorted(lines, key=lambda line: line_order(line.name, line.unit))


def _totals(ingredients):
    """Return the sums of the amounts by name key and unit, which may be None.

    Amounts in a large unit count towards the sum in its small unit.
    """
    totals = {}
    for ingredient in ingredients:
        if ingredient.amount is not None:
            amount, unit = _in_small_unit(ingredient.amount, ingredient.unit)
            kind = name_key(ingredient.name), unit
            totals[kind] = totals.get(kind, 0) + amount
    return totals


def _in_small_unit(amount, unit):
    """Return the amount and its unit, with a large unit turned into the small."""
    if unit in _SMALL_UNITS:
        return amount * _SMALL_PER_LARGE, _SMALL_UNITS[unit]
    return amount, unit


def _in_printed_unit(amount, unit):
    """Return a sum and its unit as the list shows them: large from one of it up."""
    if unit in _LARGE_UNITS and amount >= _SMALL_PER_LARGE:
        return amount / _SMALL_PER_LARGE, _LARGE_UNITS[unit]
    return amount, unit
