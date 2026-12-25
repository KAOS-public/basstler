"""Gathering: one line for a thing, however often the text has it."""
from model import Ingredient
from units import to_printed_unit, to_summing_unit


def gathered_order(name, unit=None):
    """Sort key for a line of a gathering command, one that prints a line per thing.

    Lines go by name; of equal names, the line without a unit comes first, then
    the others by the unit printed on them. Commands that print something for
    each recipe are not gathering and keep the order of the text.
    """
    return name, unit or ""


def to_buy(needed, at_home):
    """Return the ingredients to buy for those needed, in the order to print.

    What is at home without an amount is always enough; amounts at home are
    taken off the sums of the same unit.
    """
    totals = _without_home(_total_amounts(needed), at_home)
    # Only the needed ingredients decide the spelling.
    return _gathered_ingredients(totals, _first_spellings(needed))


def in_stock(at_home):
    """Return what is at home, added up, in the order to print."""
    unlimited = _unlimited_names(at_home)
    # Of a name that is always enough, only the lines without amount count.
    counted = [one for one in at_home if one.amount is None or one.name not in unlimited]
    return _gathered_ingredients(_total_amounts(counted), _first_spellings(at_home))


def _first_spellings(ingredients):
    """Map every name to the one of its equals that comes first."""
    # A dict keeps the first of equal keys.
    found = dict.fromkeys(one.name for one in ingredients)
    return {name: name for name in found}


def _total_amounts(ingredients):
    """Map (name, unit) to the sum of its amounts.

    Units that belong together share one sum, held in the unit it is added up in.
    A name that never has an amount is mapped from (name, None) to None.
    """
    totals = {}
    for one in ingredients:
        if one.amount is not None:
            amount, unit = to_summing_unit(one.amount, one.unit)
            key = one.name, unit
            totals[key] = totals.get(key, 0) + amount
    measured = {name for name, _ in totals}
    for one in ingredients:
        if one.name not in measured:
            totals[one.name, None] = None
    return totals


def _unlimited_names(at_home):
    """Return the names that are at home without an amount."""
    return {one.name for one in at_home if one.amount is None}


def _without_home(needed, at_home):
    """Return the sums of _total_amounts less what is at home."""
    unlimited = _unlimited_names(at_home)
    present = {one.name for one in at_home}
    stored = _total_amounts(at_home)
    remaining = {}
    for (name, unit), total in needed.items():
        if name in unlimited:
            continue
        if total is None:
            # Needed without amount: any of it at home will do.
            if name not in present:
                remaining[name, unit] = None
            continue
        rest = total - stored.get((name, unit), 0)
        if rest > 0:
            remaining[name, unit] = rest
    return remaining


def _gathered_ingredients(totals, spellings):
    """Turn the sums of _total_amounts into one ingredient each, sorted."""
    ingredients = [
        _summed_ingredient(spellings[name], total, unit)
        for (name, unit), total in totals.items()
    ]
    # Lines of one name go by the unit printed on them, so sort after choosing it.
    ingredients.sort(key=lambda one: gathered_order(one.name, one.unit))
    return ingredients


def _summed_ingredient(name, total, unit):
    """Return the ingredient for a sum. The total is None for a name without amount."""
    if total is None:
        return Ingredient(name)
    return Ingredient(name, *to_printed_unit(total, unit))
