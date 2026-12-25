"""What the ingredients and the tags of all recipes are together."""

from collections import Counter
from fractions import Fraction

from graph import post_order
from names import name_key
from recipes import SERVES_KEY, TAGS_KEY, Ingredient
from scaling import scaled_ingredient
from units import in_fitting_unit, in_small_unit


def as_written(recipe):
    """Return the factor of a recipe whose amounts are needed as they are."""
    return Fraction(1)


def needed_ingredients(recipes, with_optional=True, factor_of=as_written):
    """Return the ingredients that the recipes need, in text order.

    A recipe among them is replaced by its own ingredients, in the amounts for
    the needed servings. Each recipe's ingredients are listed only once, where
    it is needed first, with the amounts that all its uses need together. So a
    recipe that is used very often costs no more time than one used once.
    Without the optional ones, neither they nor what they bring are listed.
    The function factor_of says how often each of the recipes is needed.
    """

    def used(recipe):
        ingredients = recipe.ingredients
        return [i for i in ingredients if with_optional or not i.optional]

    factors = use_factors({r: factor_of(r) for r in recipes}, used)
    listed = set()
    needed = []
    # What is still to do, the next last: an ingredient and where it stands.
    stack = [
        (None, Ingredient(r.title, is_recipe=True, target=r))
        for r in reversed(recipes)
    ]
    while stack:
        owner, ingredient = stack.pop()
        target = ingredient.target
        if target is None:
            needed.append(scaled_ingredient(ingredient, factors[owner]))
        elif target not in listed:
            listed.add(target)
            stack.extend((target, i) for i in reversed(used(target)))
    return needed


def use_factors(start_factors, used):
    """Map each recipe that is needed to how often its amounts are needed.

    Each of the starting recipes is needed as often as its start factor says,
    and on top of that as other recipes use it. The function used returns the ingredients of a recipe
    that count; no recipe may lead back to itself through them.
    """

    def targets(recipe):
        return [i.target for i in used(recipe) if i.target]

    factors = dict(start_factors)
    # Every recipe comes before those that it uses, so its factor is complete.
    for recipe in reversed(post_order(list(start_factors), targets)):
        for line in used(recipe):
            if line.target:
                servings = factors[recipe] * line.amount
                share = servings / line.target.info[SERVES_KEY]
                factors[line.target] = factors.get(line.target, 0) + share
    return factors


def all_names(ingredients):
    """Return each ingredient name once, in the order of names."""
    spellings = ingredient_spellings(ingredients)
    return [spellings[key] for key in sorted(spellings)]


def shopping_list(ingredients, at_home):
    """Return the sums of what the ingredients need beyond what is at home."""
    sums = still_needed(unit_sums(ingredients), at_home)
    # Only the needed ingredients decide the spellings.
    return listed_sums(ingredient_spellings(ingredients), sums)


def stock_list(at_home):
    """Return the sums of what is at home."""
    sums = unit_sums(at_home)
    # Where there is always enough, no amount is listed.
    sums.update({key: {} for key in unlimited_keys(at_home)})
    return listed_sums(ingredient_spellings(at_home), sums)


def listed_sums(spellings, sums):
    """Return the sums as ingredients: in the order of names, then of units."""
    return [
        ingredient
        for key in sorted(sums)
        for ingredient in ingredients_of(spellings[key], sums[key])
    ]


def still_needed(needed, at_home):
    """Return the sums of needed amounts without what is at home.

    A name of which nothing has to be bought is left out.
    """
    unlimited = unlimited_keys(at_home)
    home = unit_sums(at_home)
    left = {}
    for key, units in needed.items():
        if key in unlimited:
            continue
        if units:
            rest = amounts_beyond(units, home.get(key, {}))
            if rest:
                left[key] = rest
        elif key not in home:
            # Needed without an amount, so any amount at home is enough.
            left[key] = units
    return left


def amounts_beyond(needed, home):
    """Return for each unit how much more is needed than is at home."""
    return {
        unit: total - home.get(unit, 0)
        for unit, total in needed.items()
        if total > home.get(unit, 0)
    }


def unlimited_keys(at_home):
    """Return the keys of the names at home that have no amount."""
    return {name_key(i.name) for i in at_home if i.amount is None}


def ingredient_spellings(ingredients):
    """Map the key of each ingredient name to its first spelling."""
    return first_spellings(i.name for i in ingredients)


def first_spellings(names):
    """Map the key of each name to the first spelling among the names."""
    spellings = {}
    for name in names:
        spellings.setdefault(name_key(name), name)
    return spellings


def unit_sums(ingredients):
    """Map the key of each name to the sum of its amounts for each unit.

    The unit of amounts without a unit is None. Amounts in a large unit count
    towards the sum of its small unit. A name that never has an amount has no
    sums.
    """
    sums = {}
    for ingredient in ingredients:
        units = sums.setdefault(name_key(ingredient.name), {})
        if ingredient.amount is not None:
            amount, unit = in_small_unit(ingredient.amount, ingredient.unit)
            units[unit] = units.get(unit, 0) + amount
    return sums


def ingredients_of(name, units):
    """Return the ingredients for one name, given its sums by unit."""
    if not units:
        return [Ingredient(name)]
    fitted = [in_fitting_unit(total, unit) for unit, total in units.items()]
    # The printed units give the order; no unit comes before all units.
    fitted.sort(key=lambda pair: pair[1] or "")
    return [Ingredient(name, amount, unit) for amount, unit in fitted]


def tag_counts(recipes):
    """Return each tag with its number of recipes, in the order of names."""
    tags = [tag for recipe in recipes for tag in tags_of(recipe)]
    spellings = first_spellings(tags)
    # No recipe has a tag twice, so each occurrence stands for one recipe.
    counts = Counter(map(name_key, tags))
    return [(spellings[key], counts[key]) for key in sorted(counts)]


def recipes_tagged(recipes, tag):
    """Return the recipes that have the tag, in text order."""
    key = name_key(tag)
    return [r for r in recipes if key in map(name_key, tags_of(r))]


def tags_of(recipe):
    return recipe.info.get(TAGS_KEY, [])
