"""Recipes written as JSON, on one line and without spaces outside of strings.

The json module is not used: amounts need the digits of format_amount, and only
the three characters of _ESCAPES may be escaped.
"""

from amounts import format_amount
from recipes import SERVES, TIME, Reference

_ESCAPES = str.maketrans({'"': '\\"', "\\": "\\\\", "\t": "\\t"})


def recipes_json(recipes):
    """Return the JSON array of the recipes, in their order."""
    return _array(_recipe(recipe) for recipe in recipes)


def _recipe(recipe):
    serves = recipe.information.get(SERVES)
    time = recipe.information.get(TIME)
    # The order of the arguments is the order of the keys.
    return _object(
        title=_string(str(recipe.title)),
        serves=None if serves is None else str(serves),
        time=None if time is None else str(time.minutes),
        tags=_tags(recipe.tags),
        ingredients=_array(_ingredient(item) for item in recipe.ingredients),
        steps=_array(_string(step) for step in recipe.printed_steps),
    )


def _tags(tags):
    """The array of the tags, or None without tags, so that the key is left out."""
    return _array(_string(str(tag)) for tag in tags) if tags else None


def _ingredient(ingredient):
    amount, unit = ingredient.amount, ingredient.unit
    name_key = "recipe" if isinstance(ingredient, Reference) else "name"
    return _object(
        **{name_key: _string(str(ingredient.name))},
        amount=None if amount is None else format_amount(amount),
        unit=None if unit is None else _string(unit),
        optional="true" if ingredient.optional else None,
    )


def _string(text):
    return f'"{text.translate(_ESCAPES)}"'


def _array(values):
    """An array of values that are JSON already."""
    return f"[{','.join(values)}]"


def _object(**members):
    """An object of values that are JSON already; a member that is None is left out."""
    written = (
        f"{_string(key)}:{value}"
        for key, value in members.items()
        if value is not None
    )
    return f"{{{','.join(written)}}}"
