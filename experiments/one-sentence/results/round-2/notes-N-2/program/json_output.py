"""Recipes as JSON for other programs.

Written by hand, not with the json module: amounts must keep the digits that are
printed elsewhere, however many, and only three characters of a string change.
"""
from amounts import format_amount
from recipes import SERVES, TAGS, TIME, Reference
from steps import filled_steps

# What gets another form inside a string; all other characters stay as they are.
_ESCAPES = str.maketrans({'"': '\\"', "\\": "\\\\", "\t": "\\t"})


def format_json(recipes):
    """Return all recipes as one JSON array without spaces outside of strings."""
    return _array(map(_recipe, recipes))


# The helpers below take and return values that are already written as JSON.
def _string(text):
    return f'"{str(text).translate(_ESCAPES)}"'


def _array(items):
    return f"[{','.join(items)}]"


def _strings(texts):
    return _array(map(_string, texts))


def _object(members):
    """Write (key, value) pairs in their order, leaving out those with value None."""
    written = (f"{_string(key)}:{value}" for key, value in members if value is not None)
    return f"{{{','.join(written)}}}"


def _optional(write, value):
    """Return the written value, or None for a value that is not given."""
    return None if value is None else write(value)


def _recipe(recipe):
    return _object(
        [
            ("title", _string(recipe.title)),
            ("serves", _optional(str, recipe.information.get(SERVES))),
            # The time stays a number of minutes.
            ("time", _optional(str, recipe.information.get(TIME))),
            ("tags", _optional(_strings, recipe.information.get(TAGS))),
            ("ingredients", _array(map(_ingredient, recipe.ingredients))),
            ("steps", _strings(filled_steps(recipe))),
        ]
    )


def _ingredient(ingredient):
    name_key = "recipe" if isinstance(ingredient, Reference) else "name"
    return _object(
        [
            (name_key, _string(ingredient.name)),
            ("amount", _optional(format_amount, ingredient.amount)),
            ("unit", _optional(_string, ingredient.unit)),
            ("optional", "true" if ingredient.optional else None),
        ]
    )
