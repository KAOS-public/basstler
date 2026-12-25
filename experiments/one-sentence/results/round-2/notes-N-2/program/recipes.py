"""Turns the text of recipes into Recipe objects."""
import re
from dataclasses import dataclass, field, replace
from typing import Callable

from amounts import NUMBER_PATTERN, WHOLE_PATTERN, read_number
from errors import RecipeError, TextError
from model import SERVES, Book, Ingredient, Recipe, Reference
from names import BLANKS, Name
from nesting import link_references
from steps import named_in
from tags import format_tags, read_tags
from times import format_time, read_time

TITLE, INGREDIENT, STEP = "#", "-", ">"
# Before the first title: an ingredient that is at home.
HOME = "+"
MARKS = (TITLE, INGREDIENT, STEP, HOME)
# At the end of an ingredient line: the ingredient can be left out.
OPTIONAL = "?"
# At the start of an ingredient: it is another recipe.
REFERENCE = "@"
# The keys of the information lines besides SERVES: time a recipe takes, and the
# groups it is in.
TIME, TAGS = "time", "tags"
# What follows the colon of an ingredient: an amount and maybe a unit.
MEASURE = re.compile(rf"[ \t]*({NUMBER_PATTERN})(?:[ \t]+([a-z]+))?")


def read_servings(written):
    """Return the number of servings, or None if the text is not one."""
    if re.fullmatch(WHOLE_PATTERN, written):
        return int(written)
    return None


@dataclass(frozen=True)
class InformationKey:
    """How the value of an information line is read and printed.

    read returns the value of the written text, or None if the text does not
    have the form the key asks for. write returns the text to print for a value.
    """

    read: Callable
    write: Callable


INFORMATION_KEYS = {
    SERVES: InformationKey(read_servings, str),
    TIME: InformationKey(read_time, format_time),
    TAGS: InformationKey(read_tags, format_tags),
}


@dataclass
class _Reading:
    """What the lines read so far mean for the next one.

    A wrong line counts as standing where it stands, but what it says is not kept.
    """

    recipes: list = field(default_factory=list)
    at_home: list = field(default_factory=list)
    titles: set = field(default_factory=set)
    # These two are about the last recipe: the keys of its information lines, and
    # whether it has an ingredient or step line.
    given_keys: set = field(default_factory=set)
    has_body: bool = False
    # (line number, recipe, reference) for every reference, to be linked at the end.
    references: list = field(default_factory=list)
    # (line number, recipe, text) for every step, to be checked at the end.
    steps: list = field(default_factory=list)

    def start_recipe(self, number):
        """Add a recipe, still without a title, and return it."""
        self.recipes.append(Recipe(title=None, line=number))
        self.given_keys = set()
        self.has_body = False
        return self.recipes[-1]

    def current_recipe(self, number):
        """Return the recipe that the line belongs to."""
        if not self.recipes:
            raise RecipeError(number, "no recipe yet")
        return self.recipes[-1]


def parse(text):
    """Return the Book of the text, or raise TextError with all wrong lines."""
    reading = _Reading()
    wrong_lines = []
    for number, raw_line in enumerate(text.split("\n"), start=1):
        line = raw_line.strip(BLANKS)
        if not line:
            continue
        try:
            _add_line(reading, number, line)
        except RecipeError as error:
            wrong_lines.append(error)
    link_errors = link_references(reading.recipes, reading.references)
    wrong_lines.extend(link_errors)
    wrong_lines.extend(_step_errors(reading, link_errors))
    wrong_lines.sort(key=lambda error: error.number)
    if wrong_lines:
        raise TextError(wrong_lines)
    return Book(reading.recipes, reading.at_home)


def _step_errors(reading, link_errors):
    """Return the errors of the steps that name no right ingredient of their recipe.

    An ingredient line with one of the link_errors is not right.
    """
    wrong_numbers = {error.number for error in link_errors}
    # By identity: equal references can stand in several lines.
    wrong = {id(one) for number, _, one in reading.references if number in wrong_numbers}
    # By the title line, which every recipe has, even one without a right title.
    names = {
        recipe.line: {one.name for one in recipe.ingredients if id(one) not in wrong}
        for recipe in reading.recipes
    }
    return [
        RecipeError(number, "unknown ingredient")
        for number, recipe, step in reading.steps
        if not names[recipe.line].issuperset(named_in(step))
    ]


def _add_line(reading, number, line):
    if line[0] not in MARKS:
        _add_information(reading, number, line)
    elif line[0] == TITLE:
        _add_title(reading, number, line)
    elif line[0] == HOME:
        _add_at_home(reading, number, line)
    else:
        _add_to_body(reading, number, line)


def _add_title(reading, number, line):
    # Even a wrong title line starts a recipe.
    recipe = reading.start_recipe(number)
    title = Name(_text_after_mark(number, line))
    if title in reading.titles:
        raise RecipeError(number, "duplicate title")
    reading.titles.add(title)
    recipe.title = title


def _add_at_home(reading, number, line):
    content = _text_after_mark(number, line)
    # Any title line, even a wrong one, ends what is at home.
    if reading.recipes:
        raise RecipeError(number, "too late")
    # The marks for optional and for another recipe are part of the name here.
    reading.at_home.append(_parse_name_and_measure(number, content))


def _add_to_body(reading, number, line):
    """Add an ingredient or a step to its recipe."""
    # Even a wrong line makes later information too late.
    reading.has_body = True
    content = _text_after_mark(number, line)
    recipe = reading.current_recipe(number)
    if line[0] == INGREDIENT:
        _add_ingredient(reading, number, recipe, content)
    else:
        recipe.steps.append(content)
        # The ingredients may follow, so the step is checked later.
        reading.steps.append((number, recipe, content))


def _add_ingredient(reading, number, recipe, content):
    ingredient = _parse_ingredient(number, content)
    recipe.ingredients.append(ingredient)
    if isinstance(ingredient, Reference):
        reading.references.append((number, recipe, ingredient))


def _add_information(reading, number, line):
    """Add a stripped line without a mark to the information of its recipe."""
    key, colon, written = line.partition(":")
    key = key.rstrip(BLANKS)
    if not colon or key not in INFORMATION_KEYS:
        raise RecipeError(number, "unknown line")
    recipe = reading.current_recipe(number)
    if reading.has_body:
        raise RecipeError(number, "too late")
    if key in reading.given_keys:
        raise RecipeError(number, "given twice")
    # The key is given even if its value turns out to be bad.
    reading.given_keys.add(key)
    value = INFORMATION_KEYS[key].read(written.strip(BLANKS))
    if value is None:
        raise RecipeError(number, "bad value")
    recipe.information[key] = value


def _parse_ingredient(number, content):
    """Read the text of an ingredient line, which may end with the optional mark."""
    if not content.endswith(OPTIONAL):
        return _parse_unmarked(number, content)
    unmarked = content.removesuffix(OPTIONAL).rstrip(BLANKS)
    ingredient = _parse_unmarked(number, unmarked)
    return replace(ingredient, optional=True)


def _parse_unmarked(number, content):
    """Read an ingredient without the optional mark: a reference or a plain one."""
    if content.startswith(REFERENCE):
        return _parse_reference(number, content.removeprefix(REFERENCE))
    return _parse_name_and_measure(number, content)


def _parse_reference(number, content):
    """Read the title and the servings that follow the reference mark."""
    ingredient = _parse_name_and_measure(number, content.lstrip(BLANKS))
    if ingredient.amount is None or ingredient.unit is not None:
        raise RecipeError(number, "bad amount")
    return Reference(ingredient.name, ingredient.amount)


def _parse_name_and_measure(number, content):
    name, colon, rest = content.partition(":")
    name = name.rstrip(BLANKS)
    if not name:
        raise RecipeError(number, "missing name")
    if not colon:
        return Ingredient(Name(name))
    return Ingredient(Name(name), *_parse_measure(number, rest))


def _parse_measure(number, text):
    """Return the amount and the unit, which may be None."""
    match = MEASURE.fullmatch(text)
    if match:
        written, unit = match.groups()
        amount = read_number(written)
        if amount:
            return amount, unit
    raise RecipeError(number, "bad amount")


def _text_after_mark(number, line):
    """Return the text of a stripped line that starts with a mark."""
    content = line[1:].lstrip(BLANKS)
    if not content:
        raise RecipeError(number, "missing text")
    return content
