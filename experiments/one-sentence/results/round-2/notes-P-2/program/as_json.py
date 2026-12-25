"""Recipes written as JSON for other programs.

The json module is not used: it would escape more characters than wanted, and
amounts must keep the digits that they are printed with.
"""

from amounts import format_amount
from recipes import SERVES_KEY, TAGS_KEY, TIME_KEY
from steps import filled_steps

# Only these characters are written in another way, all others stay.
ESCAPES = str.maketrans({'"': '\\"', "\\": "\\\\", "\t": "\\t"})


def recipes_json(recipes):
    """Return all recipes as one array."""
    return json_array(map(recipe_json, recipes))


def recipe_json(recipe):
    ingredients = map(ingredient_json, recipe.ingredients)
    return json_object(
        [
            ("title", json_string(recipe.title)),
            *(
                (key, write(recipe.info[key]))
                for key, write in INFO_WRITERS.items()
                if key in recipe.info
            ),
            ("ingredients", json_array(ingredients)),
            ("steps", strings_json(filled_steps(recipe))),
        ]
    )


def strings_json(texts):
    return json_array(map(json_string, texts))


def ingredient_json(ingredient):
    name_member = "recipe" if ingredient.is_recipe else "name"
    members = [(name_member, json_string(ingredient.name))]
    if ingredient.amount is not None:
        members.append(("amount", format_amount(ingredient.amount)))
    if ingredient.unit:
        members.append(("unit", json_string(ingredient.unit)))
    if ingredient.optional:
        members.append(("optional", "true"))
    return json_object(members)


def json_object(members):
    """Write an object from its keys, each with its value already in JSON."""
    pairs = (f"{json_string(key)}:{value}" for key, value in members)
    return "{" + ",".join(pairs) + "}"


def json_array(values):
    """Write an array from values that are already in JSON."""
    return "[" + ",".join(values) + "]"


def json_string(text):
    return f'"{text.translate(ESCAPES)}"'


# The information of a recipe, in the order in which its keys are written,
# each with what writes its value. Servings and minutes are whole numbers,
# written as they are.
INFO_WRITERS = {SERVES_KEY: str, TIME_KEY: str, TAGS_KEY: strings_json}
