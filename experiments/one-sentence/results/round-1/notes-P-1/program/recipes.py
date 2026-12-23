"""Reads recipes kept as plain text."""

import re
from dataclasses import dataclass, field
from fractions import Fraction

from amounts import BLANKS, WHOLE, WRITTEN_AMOUNT, read_amount
from durations import format_duration, read_duration
from linking import Reference, link
from names import name_key, tidy_name
from steps import unknown_ingredient_lines
from tags import format_tags, read_tags

TITLE, INGREDIENT, STEP = "#", "-", ">"
MARKS = (TITLE, INGREDIENT, STEP)
# The mark of a line that tells what is at home, above the first title.
AT_HOME = "+"
# At the end of an ingredient line: the ingredient can be left out.
OPTIONAL = "?"
# At the start of an ingredient: it is another recipe.
REFERENCE = "@"
# What may follow the colon of an ingredient: an amount and perhaps a unit.
AMOUNT = re.compile(f"[{BLANKS}]*({WRITTEN_AMOUNT})(?:[{BLANKS}]+([a-z]+))?")


def read_servings(written):
    """Return the number of servings, or None if it is wrongly written."""
    return int(written) if re.fullmatch(WHOLE, written) else None


# By the key of an information line: returns its value, or None if it is bad.
INFORMATION_READERS = {
    "serves": read_servings,
    "time": read_duration,
    "tags": read_tags,
}
# By the same keys: returns the value as it is printed.
INFORMATION_WRITERS = {
    "serves": str,
    "time": format_duration,
    "tags": format_tags,
}


@dataclass
class Ingredient:
    name: str
    amount: Fraction | None = None
    unit: str | None = None
    optional: bool = False
    # The recipe that this ingredient is, if it is one; the name is its title.
    recipe: "Recipe | None" = field(default=None, compare=False, repr=False)


@dataclass
class Recipe:
    title: str
    ingredients: list[Ingredient] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)
    # Values of the information lines by key, in the order of the text.
    information: dict[str, int | list[str]] = field(default_factory=dict)


def all_ingredients(recipes):
    """Return the ingredients of all the recipes in the order of the text."""
    return [ingredient for recipe in recipes for ingredient in recipe.ingredients]


@dataclass
class Contents:
    """All that a text says."""

    # In the order of the text, both of them.
    recipes: list[Recipe]
    at_home: list[Ingredient]


class RecipeError(Exception):
    """The wrong lines of a text; as a string it is the first of them."""

    def __init__(self, lines):
        super().__init__(lines[0])
        # One message for every wrong line, in the order of the text.
        self.lines = lines


class _LineError(Exception):
    """What is wrong with the line that is being read."""


@dataclass
class _Section:
    """A title line with what the lines below it are judged by.

    Wrong lines count here too, though the recipe gets nothing of what they say.
    """

    recipe: Recipe
    # Whether an ingredient or step line stands here.
    has_body: bool = False
    # The keys of the information lines that stand here.
    given_keys: set[str] = field(default_factory=set)


@dataclass
class _Text:
    """What has been read of a text."""

    # By the key of the title, in the order of the text.
    recipes: dict[str, Recipe] = field(default_factory=dict)
    # That of the last title line, even of a wrong one.
    section: _Section | None = None
    # The number of the line that is being read.
    number: int = 0
    # The ingredient lines that name a recipe.
    references: list[Reference] = field(default_factory=list)
    # The number, the recipe and the text of every step line.
    step_lines: list[tuple[int, Recipe, str]] = field(default_factory=list)
    # What is at home, in the order of the text.
    at_home: list[Ingredient] = field(default_factory=list)


def parse(text):
    """Return the recipes of the text in order, or raise RecipeError."""
    return read_contents(text).recipes


def read_contents(text):
    """Return the Contents of the text, or raise RecipeError."""
    read = _Text()
    wrong_lines = []
    # Only "\n" ends a line, so str.splitlines would split too much.
    for number, raw_line in enumerate(text.split("\n"), start=1):
        line = raw_line.strip(BLANKS)
        if not line:
            continue
        read.number = number
        try:
            _read_line(read, line)
        except _LineError as error:
            wrong_lines.append((number, str(error)))
    wrong_lines.extend(_check_names(read))
    if wrong_lines:
        lines = [f"line {number}: {fault}" for number, fault in sorted(wrong_lines)]
        raise RecipeError(lines)
    return Contents(list(read.recipes.values()), read.at_home)


def _check_names(read):
    """Return (number, message) for the lines that name something wrongly.

    This needs the whole text: what is named may stand below.
    """
    wrong_references = link(read.references, read.recipes)
    numbers = {number for number, _ in wrong_references}
    wrong_ingredients = [
        reference.ingredient
        for reference in read.references
        if reference.number in numbers
    ]
    wrong_steps = unknown_ingredient_lines(read.step_lines, wrong_ingredients)
    return wrong_references + wrong_steps


def _read_line(read, line):
    mark, text = line[0], line[1:].lstrip(BLANKS)
    if mark == TITLE:
        _read_title(read, text)
    elif mark == AT_HOME:
        _read_home_line(read, text)
    elif mark in MARKS:
        _read_body_line(read, mark, text)
    else:
        _read_information(read, line)


def _read_title(read, text):
    recipe = Recipe(tidy_name(text))
    # Even a wrong title line starts a new recipe.
    read.section = _Section(recipe)
    _check_text(text)
    key = name_key(recipe.title)
    if key in read.recipes:
        raise _LineError("duplicate title")
    read.recipes[key] = recipe


def _read_body_line(read, mark, text):
    """Read an ingredient or step line."""
    # Even a wrong one makes a later information line too late.
    if read.section:
        read.section.has_body = True
    _check_text(text)
    recipe = _current_section(read).recipe
    if mark == STEP:
        recipe.steps.append(text)
        read.step_lines.append((read.number, recipe, text))
    elif text.startswith(REFERENCE):
        ingredient = _read_reference(text)
        recipe.ingredients.append(ingredient)
        read.references.append(Reference(read.number, recipe, ingredient))
    else:
        recipe.ingredients.append(_read_ingredient(text))


def _read_home_line(read, text):
    """Read a line that tells what is at home."""
    _check_text(text)
    # Even a wrong title line makes it too late.
    if read.section:
        raise _LineError("too late")
    read.at_home.append(_read_name_and_amount(text))


def _read_information(read, line):
    key, colon, written = line.partition(":")
    key = key.rstrip(BLANKS)
    if not colon or key not in INFORMATION_READERS:
        raise _LineError("unknown line")
    section = _current_section(read)
    _check_place(section, key)
    # The key is given even if its value turns out to be bad.
    section.given_keys.add(key)
    value = INFORMATION_READERS[key](written.lstrip(BLANKS))
    if value is None:
        raise _LineError("bad value")
    section.recipe.information[key] = value


def _check_place(section, key):
    """Raise _LineError if no information line with the key may stand here."""
    if section.has_body:
        raise _LineError("too late")
    if key in section.given_keys:
        raise _LineError("given twice")


def _check_text(text):
    """Raise _LineError if nothing follows the mark of a line."""
    if not text:
        raise _LineError("missing text")


def _current_section(read):
    """Return the section that the line belongs to."""
    if not read.section:
        raise _LineError("no recipe yet")
    return read.section


def _read_ingredient(text):
    unmarked = text.removesuffix(OPTIONAL)
    ingredient = _read_name_and_amount(unmarked.rstrip(BLANKS))
    ingredient.optional = unmarked != text
    return ingredient


def _read_name_and_amount(text):
    """Read a name, perhaps followed by a colon and an amount."""
    name, colon, rest = text.partition(":")
    name = tidy_name(name)
    if not name:
        raise _LineError("missing name")
    amount, unit = _read_amount_and_unit(rest) if colon else (None, None)
    return Ingredient(name, amount, unit)


def _read_reference(text):
    """Read an ingredient that is a recipe: it needs an amount without a unit."""
    ingredient = _read_ingredient(text.removeprefix(REFERENCE))
    if ingredient.amount is None or ingredient.unit:
        raise _LineError("bad amount")
    return ingredient


def _read_amount_and_unit(text):
    match = AMOUNT.fullmatch(text)
    # A wrongly written amount counts as zero: both are bad.
    amount = read_amount(match[1]) if match else 0
    if not amount:
        raise _LineError("bad amount")
    return amount, match[2]
