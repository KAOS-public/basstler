"""Gathering: one line for a thing, however many recipes contain it.

What is at home can be taken away from what is needed.
Every command that gathers sorts its lines by gathering_order.
"""

from dataclasses import replace

from recipes import Ingredient
from units import to_fitting_unit, to_small_unit


def gather(ingredients, at_home=()):
    """Return what the ingredients need together, as sorted ingredients.

    Each name has one line per unit of its amounts, and one for its amounts
    without a unit. Units that belong together, as g and kg, count as one; the
    sum decides which of them is on the line. A name without any amount has one line with the name only.
    All lines of a name are spelled as at its first place among the ingredients.

    What is at home is taken away: see _take_away. A name without any amount
    has no line if any of it is at home.
    """
    spellings = _first_spellings(ingredients)
    totals = _add_up(ingredients)
    lines = [
        Ingredient(spellings[name], *to_fitting_unit(total, unit))
        for (name, unit), total in _take_away(totals, at_home).items()
    ]
    # Neither a name with amounts, even if all are at home, nor one at home.
    settled = {name for name, _ in totals} | {each.name for each in at_home}
    lines.extend(Ingredient(name) for name in spellings if name not in settled)
    return sorted(lines, key=lambda line: gathering_order(line.name, line.unit))


def gather_stock(at_home):
    """Return what is at home, gathered.

    A name of which there is always enough has one line with the name only.
    """
    enough = _always_enough(at_home)
    return gather(
        [
            replace(each, amount=None, unit=None) if each.name in enough else each
            for each in at_home
        ]
    )


def _always_enough(at_home):
    """Return the names that are at home without an amount."""
    return {each.name for each in at_home if each.amount is None}


def _take_away(totals, at_home):
    """Return what remains to get of the totals, as _add_up returns them.

    Nothing remains of a name of which there is always enough at home. Else the
    amounts at home are subtracted from the totals with the same name and unit.
    """
    enough = _always_enough(at_home)
    owned = _add_up(at_home)
    return {
        (name, unit): total - owned.get((name, unit), 0)
        for (name, unit), total in totals.items()
        if name not in enough and total > owned.get((name, unit), 0)
    }


def _first_spellings(ingredients):
    """Return a dict from each name to the way it is written first."""
    spellings = {}
    for ingredient in ingredients:
        spellings.setdefault(ingredient.name, ingredient.name)
    return spellings


def _add_up(ingredients):
    """Return the sums of the amounts, keyed by name and unit.

    A large unit is added up in its small one.
    """
    totals = {}
    for ingredient in ingredients:
        if ingredient.amount is not None:
            amount, unit = to_small_unit(ingredient.amount, ingredient.unit)
            key = ingredient.name, unit
            totals[key] = totals.get(key, 0) + amount
    return totals


def gathering_order(name, unit=None):
    """Return the sort key of a line, given its name and the unit printed on it.

    Names are compared in small letters, by Unicode number. Among lines with the
    same name, one without a unit comes first, then the units alphabetically.
    """
    return name.lower(), unit or ""
