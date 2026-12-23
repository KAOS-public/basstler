"""Gathering: one line for a thing, however many recipes contain it.

Every command that gathers sorts its lines by line_order.
"""

from collections import Counter
from dataclasses import replace

from model import SERVES, Ingredient, SubRecipe
from names import name_key
from recipes import TAGS
from scaling import scale_ingredient
from units import to_printed_unit, to_summing_unit


def line_order(name, unit=None):
    """Return the sort key of a gathered line, from what is printed on it."""
    # Strings compare by Unicode number. No unit, as "", comes first.
    return name_key(name), unit or ""


def ingredient_names(recipes):
    """Return each ingredient name once, spelled as where it first occurs."""
    spelled = _spellings(each.name for each in _all_ingredients(recipes))
    return sorted(spelled.values(), key=line_order)


def shopping_list(recipes, at_home, with_optional=False):
    """Return what is to buy for all recipes, one Ingredient for each line.

    What is at home, a list of Ingredients, is not bought.
    """
    ingredients = [
        each for each in _all_ingredients(recipes) if with_optional or not each.optional
    ]
    spelled = _spellings(each.name for each in ingredients)
    needed = _sum_amounts(ingredients)
    missing = _subtract(_without_names(needed, _plentiful(at_home)), at_home)
    with_amount = {key for key, _ in needed}
    home_keys = {name_key(each.name) for each in at_home}
    bare = spelled.keys() - with_amount - home_keys
    return _gathered_lines(spelled, missing, bare)


def stock_list(at_home):
    """Return what is at home, one Ingredient for each line."""
    spelled = _spellings(each.name for each in at_home)
    plentiful = _plentiful(at_home)
    sums = _without_names(_sum_amounts(at_home), plentiful)
    return _gathered_lines(spelled, sums, plentiful)


def _plentiful(at_home):
    """Return the name keys of what there is always enough of."""
    return {name_key(each.name) for each in at_home if each.amount is None}


def _without_names(sums, keys):
    """Return the sums of all names but those of the name keys."""
    return {key: amount for key, amount in sums.items() if key[0] not in keys}


def _subtract(needed, at_home):
    """Return the sums of what is needed beyond the amounts at home."""
    present = _sum_amounts(at_home)
    left = {key: amount - present.get(key, 0) for key, amount in needed.items()}
    return {key: amount for key, amount in left.items() if amount > 0}


def _gathered_lines(spelled, sums, bare):
    """Return the lines of the sums and of the names without an amount, sorted.

    Names are given by their keys, which spelled turns into what is printed.
    """
    lines = [
        Ingredient(spelled[key], *to_printed_unit(amount, unit))
        for (key, unit), amount in sums.items()
    ]
    lines += [Ingredient(spelled[key]) for key in bare]
    return sorted(lines, key=lambda line: line_order(line.name, line.unit))


def tag_counts(recipes):
    """Return each tag, spelled as where it first occurs, with its recipes."""
    tags = [tag for recipe in recipes for tag in recipe.information.get(TAGS, [])]
    spelled = _spellings(tags)
    # A recipe has a tag only once, so this counts recipes.
    counts = Counter(map(name_key, tags))
    lines = [(spelled[key], counts[key]) for key in spelled]
    return sorted(lines, key=lambda line: line_order(line[0]))


def _all_ingredients(recipes):
    """Return the ingredients of all recipes, in text order.

    A recipe among them is replaced by its own ingredients, at any depth.
    """
    # A stack rather than recursion, which would limit the depth.
    pending = [each for recipe in recipes for each in recipe.ingredients][::-1]
    ingredients = []
    while pending:
        each = pending.pop()
        if isinstance(each, SubRecipe):
            pending.extend(reversed(_brought_ingredients(each)))
        else:
            ingredients.append(each)
    return ingredients


def _brought_ingredients(line):
    """Return the ingredients of a recipe, as much as the line needs."""
    factor = line.amount / line.recipe.information[SERVES]
    return [
        replace(scale_ingredient(each, factor), optional=each.optional or line.optional)
        for each in line.recipe.ingredients
    ]


def _spellings(names):
    """Return the first spelling of each name, by the key of the name."""
    spelled = {}
    for name in names:
        spelled.setdefault(name_key(name), name)
    return spelled


def _sum_amounts(ingredients):
    """Return the sum of the amounts by name key and summing unit."""
    sums = {}
    for ingredient in ingredients:
        if ingredient.amount is not None:
            amount, unit = to_summing_unit(ingredient.amount, ingredient.unit)
            key = name_key(ingredient.name), unit
            sums[key] = sums.get(key, 0) + amount
    return sums
