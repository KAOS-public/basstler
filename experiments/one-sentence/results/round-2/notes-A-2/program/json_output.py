"""JSON: the recipes written for other programs.

The json module of the standard library does not fit: it cannot write an amount
with exactly the digits that show prints, and it escapes more characters than
wanted here.
"""

from amounts import format_amount
from recipes import SERVES, TAGS, TIME, RecipeLine
from steps import filled_steps

_ESCAPES = str.maketrans({'"': '\\"', "\\": "\\\\", "\t": "\\t"})


def format_json(recipes):
    """Return all recipes as one JSON array on one line."""
    return _array(map(_recipe, recipes))


def _recipe(recipe):
    return _object(
        title=_string(recipe.title),
        serves=_optional(str, recipe.information.get(SERVES)),
        time=_optional(str, recipe.information.get(TIME)),
        tags=_optional(_strings, recipe.information.get(TAGS)),
        ingredients=_array(map(_ingredient, recipe.ingredients)),
        steps=_strings(filled_steps(recipe)),
    )


def _ingredient(ingredient):
    return _object(
        **_what(ingredient),
        amount=_optional(format_amount, ingredient.amount),
        unit=_optional(_string, ingredient.unit),
        optional="true" if ingredient.optional else None,
    )


def _what(ingredient):
    """Return the first member, which says what the ingredient is."""
    if isinstance(ingredient, RecipeLine):
        return {"recipe": _string(ingredient.title)}
    return {"name": _string(ingredient.name)}


def _object(**members):
    """Return an object of written values, leaving out those that are None."""
    written = (
        f"{_string(key)}:{value}"
        for key, value in members.items()
        if value is not None
    )
    return "{" + ",".join(written) + "}"


def _array(values):
    return "[" + ",".join(values) + "]"


def _strings(texts):
    return _array(map(_string, texts))


def _string(text):
    return f'"{text.translate(_ESCAPES)}"'


def _optional(write, value):
    """Return the written value, or None if there is no value."""
    return None if value is None else write(value)
