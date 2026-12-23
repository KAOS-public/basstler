"""Recipes written as JSON, for other programs.

The json module is not used: it would escape more characters than wanted and
cannot write a number with given digits.
"""

from amounts import format_amount
from steps import printed_steps

# Every character that is not named here stays as it is.
_ESCAPES = str.maketrans({'"': '\\"', "\\": "\\\\", "\t": "\\t"})


def write_json(recipes):
    """Return the recipes as one JSON array on one line."""
    return _array(_recipe(recipe) for recipe in recipes)


def _recipe(recipe):
    # The order of the keys is fixed, whatever the order in the text.
    return _object(
        title=_string(recipe.title),
        serves=_if_given(str, recipe.information.get("serves")),
        time=_if_given(str, recipe.information.get("time")),
        tags=_if_given(_strings, recipe.information.get("tags")),
        ingredients=_array(_ingredient(item) for item in recipe.ingredients),
        steps=_strings(printed_steps(recipe)),
    )


def _ingredient(ingredient):
    # The key tells whether the ingredient is another recipe.
    kind = "name" if ingredient.recipe is None else "recipe"
    return _object(
        **{kind: _string(ingredient.name)},
        amount=_if_given(format_amount, ingredient.amount),
        unit=_if_given(_string, ingredient.unit),
        optional="true" if ingredient.optional else None,
    )


def _if_given(write, value):
    return None if value is None else write(value)


def _string(text):
    return f'"{text.translate(_ESCAPES)}"'


def _strings(texts):
    return _array(_string(text) for text in texts)


def _array(values):
    return f"[{','.join(values)}]"


def _object(**members):
    """Return an object of written values; a member that is None is left out."""
    written = (
        f"{_string(key)}:{value}" for key, value in members.items() if value is not None
    )
    return f"{{{','.join(written)}}}"
