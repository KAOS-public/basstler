"""JSON: recipes written for other programs.

The json module is not used: it escapes more characters than wanted, and
it cannot write a number with given digits.
"""

from amounts import format_number
from model import SERVES
from recipes import TAGS, TIME
from steps import filled_steps

_ESCAPES = str.maketrans({'"': '\\"', "\\": "\\\\", "\t": "\\t"})


def recipes_json(recipes):
    """Return all recipes as one JSON array without spaces."""
    return _array(map(_recipe_json, recipes))


def _recipe_json(recipe):
    information = recipe.information
    return _object(
        title=_string(recipe.title),
        serves=_optional(str, information.get(SERVES)),
        time=_optional(str, information.get(TIME)),
        tags=_optional(_strings, information.get(TAGS)),
        ingredients=_array(map(_ingredient_json, recipe.ingredients)),
        steps=_strings(filled_steps(recipe)),
    )


def _ingredient_json(ingredient):
    return _object(
        **{ingredient.json_key: _string(ingredient.name)},
        amount=_optional(format_number, ingredient.amount),
        unit=_optional(_string, ingredient.unit),
        optional="true" if ingredient.optional else None,
    )


def _optional(write, value):
    """Return the written value, or None if there is no value."""
    return None if value is None else write(value)


def _object(**members):
    """Return an object of the written values, leaving out those that are None."""
    written = ",".join(
        f"{_string(key)}:{value}" for key, value in members.items() if value is not None
    )
    return f"{{{written}}}"


def _array(values):
    return f"[{','.join(values)}]"


def _strings(texts):
    return _array(map(_string, texts))


def _string(text):
    return f'"{text.translate(_ESCAPES)}"'
