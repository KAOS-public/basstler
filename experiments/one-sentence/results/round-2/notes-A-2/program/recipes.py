"""Reads recipes from plain text."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from fractions import Fraction
from typing import NamedTuple

from amounts import AMOUNT, WHOLE, read_amount
from circles import find_components
from durations import DURATION, format_duration, read_duration
from errors import LineError, TextError
from names import BLANKS, Name
from steps import knows_all_names

TITLE = "#"
INGREDIENT = "-"
STEP = ">"
MARKS = (TITLE, INGREDIENT, STEP)
# Before the first title, the mark of a line that tells what is at home. It is
# written like an ingredient, but OPTIONAL and RECIPE mean nothing in it.
AT_HOME = "+"
# At the end of an ingredient, it says that the ingredient can be left out.
OPTIONAL = "?"
# At the start of an ingredient, it says that the ingredient is another recipe.
RECIPE = "@"
# An amount and, if wanted, blanks and a unit.
QUANTITY = re.compile(rf"({AMOUNT})(?:[{BLANKS}]+([a-z]+))?")
# The keys of the information lines with the number of servings, with the time
# a recipe takes, in minutes, and with the tags, a list of names.
SERVES = "serves"
TIME = "time"
TAGS = "tags"


class InformationKey(NamedTuple):
    """How the value of an information line is read and printed."""

    # Returns None if the written value is bad.
    read: Callable
    write: Callable


def _read_in_form(form, read):
    """Return a reader of the values that match the form, a regular expression."""
    return lambda written: read(written) if re.fullmatch(form, written) else None


def _read_tags(written):
    """Return the tags between the commas, or None if one is empty or twice there."""
    tags = [Name(each) for each in written.split(",")]
    return tags if all(tags) and len(set(tags)) == len(tags) else None


INFORMATION_KEYS = {
    SERVES: InformationKey(_read_in_form(WHOLE, int), str),
    TIME: InformationKey(_read_in_form(DURATION, read_duration), format_duration),
    TAGS: InformationKey(_read_tags, ", ".join),
}


@dataclass
class Ingredient:
    name: Name
    amount: Fraction | None = None
    unit: str | None = None
    optional: bool = False

    @property
    def plain_name(self):
        """Return the name by which a step names the ingredient."""
        return self.name


@dataclass
class RecipeLine:
    """An ingredient that is another recipe."""

    number: int  # of the line in the text
    title: Name
    amount: Fraction  # the servings needed
    optional: bool = False
    # The recipe with the title, set once the whole text has been read.
    recipe: "Recipe | None" = None
    # A recipe line has no unit.
    unit = None

    @property
    def name(self):
        """Return what is printed where an ingredient has its name."""
        return f"{RECIPE}{self.title}"

    @property
    def plain_name(self):
        """Return the name by which a step names the ingredient."""
        return self.title


@dataclass
class Step:
    number: int  # of the line in the text
    text: str  # as written, with the braces


@dataclass
class Recipe:
    # None only while reading, after a wrong title line.
    title: Name | None = None
    # The read values of the information lines by key, in text order.
    information: dict = field(default_factory=dict)
    ingredients: list = field(default_factory=list)
    steps: list = field(default_factory=list)
    # Whether an ingredient or step line, even a wrong one, has come.
    has_body: bool = False


@dataclass
class Book:
    """All that a text says."""

    recipes: list = field(default_factory=list)
    # The ingredients at home, in text order.
    at_home: list = field(default_factory=list)


def parse(text):
    """Return the Book of the text, or raise TextError for its wrong lines.

    A wrong line counts as standing where it stands, but what it says is not
    used to judge other lines.
    """
    book, wrong_lines = Book(), []
    for number, raw_line in enumerate(text.split("\n"), start=1):
        line = raw_line.strip(BLANKS)
        if not line:
            continue
        try:
            _read_line(book, number, line)
        except LineError as error:
            wrong_lines.append(error)
    # Only now all recipes are known, also those below a line.
    wrong_lines.extend(_link_recipe_lines(book.recipes))
    wrong_lines.extend(_step_errors(book.recipes, wrong_lines))
    if wrong_lines:
        raise TextError(sorted(wrong_lines, key=lambda error: error.number))
    return book


def _link_recipe_lines(recipes):
    """Give each good RecipeLine its recipe and return the errors of the others."""
    titled = {recipe.title: recipe for recipe in recipes if recipe.title is not None}
    errors, linked = [], []
    for recipe in recipes:
        for line in recipe.ingredients:
            if not isinstance(line, RecipeLine):
                continue
            try:
                line.recipe = _find_recipe(titled, line)
                linked.append((recipe.title, line))
            except LineError as error:
                errors.append(error)
    return errors + _circle_errors(titled, linked)


def _find_recipe(titled, line):
    """Return the recipe of the line, or raise LineError if it cannot be used."""
    recipe = titled.get(line.title)
    if recipe is None:
        raise LineError(line.number, "unknown recipe")
    if recipe.information.get(SERVES) is None:
        raise LineError(line.number, "no serves")
    return recipe


def _circle_errors(titled, linked):
    """Return the errors of the lines on circles.

    Takes the recipes by title and, for each line that is good so far, the
    title of the recipe it stands in and the line.
    """
    # Nothing leads to a recipe without a title, so it is on no circle.
    graph = {title: [] for title in titled}
    for title, line in linked:
        if title is not None:
            graph[title].append(line.recipe.title)
    components = find_components(graph)
    return [
        LineError(line.number, "circular recipe")
        for title, line in linked
        if title is not None and components[title] == components[line.recipe.title]
    ]


def _step_errors(recipes, wrong_lines):
    """Return the errors of the steps that name no right ingredient line.

    Takes the errors of all other wrong lines.
    """
    wrong_numbers = {error.number for error in wrong_lines}
    errors = []
    for recipe in recipes:
        # Of the ingredients, only a RecipeLine can turn out wrong after reading.
        right = [
            each
            for each in recipe.ingredients
            if not (isinstance(each, RecipeLine) and each.number in wrong_numbers)
        ]
        errors.extend(
            LineError(step.number, "unknown ingredient")
            for step in recipe.steps
            if not knows_all_names(step.text, right)
        )
    return errors


def _read_line(book, number, line):
    """Read a line that is not blank and has no outer blanks."""
    mark, content = line[0], line[1:].lstrip(BLANKS)
    if mark == TITLE:
        _read_title(book.recipes, number, content)
    elif mark in MARKS:
        _read_body_line(book.recipes, number, mark, content)
    elif mark == AT_HOME:
        _read_home_line(book, number, content)
    else:
        _read_information(book.recipes, number, line)


def _read_title(recipes, number, content):
    """Start a new recipe, which stays without a title if the line is wrong."""
    recipe = Recipe()
    recipes.append(recipe)
    _require_text(number, content)
    title = Name(content)
    if any(other.title == title for other in recipes):
        raise LineError(number, "duplicate title")
    recipe.title = title


def _read_body_line(recipes, number, mark, content):
    """Read an ingredient or a step into the last recipe."""
    if recipes:
        recipes[-1].has_body = True
    _require_text(number, content)
    if not recipes:
        raise LineError(number, "no recipe yet")
    if mark == INGREDIENT:
        recipes[-1].ingredients.append(_read_ingredient(number, content))
    else:
        recipes[-1].steps.append(Step(number, content))


def _read_home_line(book, number, content):
    """Read an ingredient at home, which must stand before all titles."""
    _require_text(number, content)
    if book.recipes:
        raise LineError(number, "too late")
    book.at_home.append(_read_plain_ingredient(number, content))


def _require_text(number, content):
    """Raise LineError if a marked line has nothing after its mark."""
    if not content:
        raise LineError(number, "missing text")


def _read_information(recipes, number, line):
    """Read "key: value", a line without a mark, into the last recipe."""
    key, colon, value = line.partition(":")
    key = key.rstrip(BLANKS)
    if not colon or key not in INFORMATION_KEYS:
        raise LineError(number, "unknown line")
    if not recipes:
        raise LineError(number, "no recipe yet")
    recipe = recipes[-1]
    if recipe.has_body:
        raise LineError(number, "too late")
    if key in recipe.information:
        raise LineError(number, "given twice")
    # A bad value is kept as None: its key has been given.
    recipe.information[key] = INFORMATION_KEYS[key].read(value.lstrip(BLANKS))
    if recipe.information[key] is None:
        raise LineError(number, "bad value")


def _read_ingredient(number, content):
    """Read "name", "name: amount unit" or "@title: amount".

    The unit may be left out. Each form may end in OPTIONAL.
    """
    optional = content.endswith(OPTIONAL)
    content = content.removesuffix(OPTIONAL).rstrip(BLANKS)
    if content.startswith(RECIPE):
        return _read_recipe_line(number, content.removeprefix(RECIPE), optional)
    return _read_plain_ingredient(number, content, optional)


def _read_plain_ingredient(number, content, optional=False):
    """Read "name" or "name: amount unit", where the unit may be left out."""
    name, colon, quantity = _split_at_colon(number, content)
    if not colon:
        return Ingredient(name, optional=optional)
    amount, unit = _read_quantity(number, quantity)
    return Ingredient(name, amount, unit, optional)


def _read_recipe_line(number, content, optional):
    """Read "title: amount", where neither may be left out."""
    title, _, quantity = _split_at_colon(number, content)
    amount, unit = _read_quantity(number, quantity)
    if unit:
        raise LineError(number, "bad amount")
    return RecipeLine(number, title, amount, optional)


def _split_at_colon(number, content):
    """Return the name before the first colon, the colon and what follows it.

    Colon and rest are empty if there is no colon. Raises LineError if there is
    no name.
    """
    name, colon, rest = content.partition(":")
    name = Name(name)
    if not name:
        raise LineError(number, "missing name")
    return name, colon, rest.lstrip(BLANKS)


def _read_quantity(number, quantity):
    """Return the amount and the unit, which is None if left out."""
    match = QUANTITY.fullmatch(quantity)
    if match:
        written, unit = match.groups()
        amount = read_amount(written)
        if amount:
            return amount, unit
    raise LineError(number, "bad amount")
