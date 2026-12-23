"""Reads recipes, and what is at home, kept as plain text."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import NamedTuple

from amounts import AMOUNT_PATTERN, BLANKS, read_amount, read_whole
from errors import RecipeError, TextError
from linking import SubRecipeLine, link_recipes
from model import SERVES, Ingredient, Recipe, SubRecipe
from names import name_key, tidy_name
from steps import StepLine, step_errors
from tags import format_tags, read_tags
from times import format_time, read_time

TITLE = "#"
INGREDIENT = "-"
STEP = ">"
AT_HOME = "+"
OPTIONAL = "?"  # at the end of an ingredient line
NAME_END = ":"
KEY_END = ":"
TIME = "time"
TAGS = "tags"


class Key(NamedTuple):
    """How the values of one key of information lines are read and printed."""

    # Returns None for a value that does not have the form of the key.
    read: Callable
    write: Callable


INFORMATION_KEYS = {
    SERVES: Key(read_whole, str),
    TIME: Key(read_time, format_time),
    TAGS: Key(read_tags, format_tags),
}


class Contents(NamedTuple):
    """What a text tells."""

    recipes: list  # in text order
    at_home: list  # an Ingredient for each line, in text order


# An amount and, after blanks, a unit if wanted.
MEASURE = re.compile(rf"({AMOUNT_PATTERN})(?:[{BLANKS}]+([a-z]+))?")


@dataclass
class _Reading:
    """What has been read of a text, as far as it matters for later lines.

    A wrong line counts as standing where it stands, but what it says is
    not used.
    """

    recipes: list = field(default_factory=list)  # in text order
    title_keys: set = field(default_factory=set)
    sub_recipe_lines: list = field(default_factory=list)  # in text order
    step_lines: list = field(default_factory=list)  # in text order
    at_home: list = field(default_factory=list)  # in text order
    # Of the latest recipe:
    given_keys: set = field(default_factory=set)  # of information lines
    has_parts: bool = False  # ingredients or steps

    def start_recipe(self, title):
        self.recipes.append(Recipe(title))
        self.given_keys = set()
        self.has_parts = False


def parse(text):
    """Return the Contents of the text, or raise TextError."""
    reading = _Reading()
    wrong_lines = []
    for number, line in enumerate(text.split("\n"), start=1):
        line = line.strip(BLANKS)
        if not line:
            continue
        try:
            _read_line(reading, number, line)
        except RecipeError as error:
            wrong_lines.append(error)
    # Last, as both need what may stand below a line.
    wrong_lines += _whole_text_errors(reading)
    if wrong_lines:
        raise TextError(sorted(wrong_lines, key=lambda error: error.number))
    return Contents(reading.recipes, reading.at_home)


def _whole_text_errors(reading):
    """Link the recipes, check the steps, and return the errors of both."""
    link_errors = link_recipes(reading.recipes, reading.sub_recipe_lines)
    wrong_numbers = {error.number for error in link_errors}
    unlinked = [
        line.ingredient
        for line in reading.sub_recipe_lines
        if line.number in wrong_numbers
    ]
    return link_errors + step_errors(reading.step_lines, unlinked)


def _read_line(reading, number, line):
    if line[0] in (TITLE, INGREDIENT, STEP, AT_HOME):
        _read_marked_line(reading, number, line)
    else:
        _read_information(reading, number, line)


def _read_marked_line(reading, number, line):
    mark, text = line[0], line[1:].lstrip(BLANKS)
    if mark == TITLE:
        _read_title(reading, number, text)
    elif mark == AT_HOME:
        _read_at_home(reading, number, text)
    else:
        _read_part(reading, number, mark, text)


def _read_title(reading, number, text):
    title = tidy_name(text)
    # First, as even a wrong title line starts a recipe.
    reading.start_recipe(title)
    _require_text(number, title)
    key = name_key(title)
    if key in reading.title_keys:
        raise RecipeError(number, "duplicate title")
    reading.title_keys.add(key)


def _read_part(reading, number, mark, text):
    # First, as even a wrong line makes later information too late.
    reading.has_parts = True
    _require_text(number, text)
    _add_part(reading, number, mark, text)


def _read_at_home(reading, number, text):
    _require_text(number, text)
    if reading.recipes:
        raise RecipeError(number, "too late")
    reading.at_home.append(_read_plain_ingredient(number, text))


def _require_text(number, text):
    if not text:
        raise RecipeError(number, "missing text")


def _read_information(reading, number, line):
    key, colon, written = line.partition(KEY_END)
    key = key.rstrip(BLANKS)
    if not colon or key not in INFORMATION_KEYS:
        raise RecipeError(number, "unknown line")
    recipe = _latest_recipe(reading, number)
    if reading.has_parts:
        raise RecipeError(number, "too late")
    if key in reading.given_keys:
        raise RecipeError(number, "given twice")
    reading.given_keys.add(key)
    value = INFORMATION_KEYS[key].read(written.lstrip(BLANKS))
    if value is None:
        raise RecipeError(number, "bad value")
    recipe.information[key] = value


def _latest_recipe(reading, number):
    if not reading.recipes:
        raise RecipeError(number, "no recipe yet")
    return reading.recipes[-1]


def _add_part(reading, number, mark, text):
    recipe = _latest_recipe(reading, number)
    if mark == INGREDIENT:
        _add_ingredient(reading, recipe, number, text)
    else:
        _add_step(reading, recipe, number, text)


def _add_step(reading, recipe, number, text):
    recipe.steps.append(text)
    reading.step_lines.append(StepLine(number, recipe, text))


def _add_ingredient(reading, recipe, number, text):
    ingredient = _read_ingredient(number, text)
    recipe.ingredients.append(ingredient)
    if isinstance(ingredient, SubRecipe):
        reading.sub_recipe_lines.append(SubRecipeLine(number, recipe, ingredient))


def _read_ingredient(number, text):
    optional = text.endswith(OPTIONAL)
    if optional:
        text = text.removesuffix(OPTIONAL).rstrip(BLANKS)
    return replace(_read_unmarked_ingredient(number, text), optional=optional)


def _read_unmarked_ingredient(number, text):
    if text.startswith(SubRecipe.mark):
        return _read_sub_recipe(number, text.removeprefix(SubRecipe.mark))
    return _read_plain_ingredient(number, text)


def _read_plain_ingredient(number, text):
    """Return the Ingredient of a text in which no mark has a meaning."""
    name, colon, rest = text.partition(NAME_END)
    name = _read_name(number, name)
    if not colon:
        return Ingredient(name)
    return Ingredient(name, *_read_measure(number, rest.lstrip(BLANKS)))


def _read_sub_recipe(number, text):
    title, _, rest = text.partition(NAME_END)
    title = _read_name(number, title)
    # Without a colon, the rest is empty and so a bad amount.
    amount, unit = _read_measure(number, rest.lstrip(BLANKS))
    if unit:
        raise RecipeError(number, "bad amount")
    return SubRecipe(title, amount)


def _read_name(number, written):
    name = tidy_name(written)
    if not name:
        raise RecipeError(number, "missing name")
    return name


def _read_measure(number, text):
    """Return the amount and the unit, which may be None."""
    found = MEASURE.fullmatch(text)
    amount = found and read_amount(found[1])
    if not amount:
        raise RecipeError(number, "bad amount")
    return amount, found[2]
