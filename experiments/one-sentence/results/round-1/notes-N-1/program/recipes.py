"""Reads recipes kept as plain text. The rules of the format are in README.md."""

import re
from dataclasses import dataclass, field
from fractions import Fraction

from amounts import AMOUNT_PATTERN, WHOLE_PATTERN, amount_value
from durations import read_duration
from errors import EveryRecipeError, RecipeError
from names import BLANKS, Name
from steps import filled_in, named_ingredients
from tags import read_tags

TITLE = "#"
INGREDIENT = "-"
STEP = ">"
AT_HOME = "+"
MARKS = (TITLE, INGREDIENT, STEP, AT_HOME)
# What an ingredient that is another recipe starts with.
REFERENCE = "@"
# What may follow the colon of an ingredient: an amount and perhaps a unit.
AMOUNT_AND_UNIT = re.compile(
    rf"[{BLANKS}]*({AMOUNT_PATTERN})(?:[{BLANKS}]+([a-z]+))?"
)

# The key of the information line with the number of servings.
SERVES = "serves"
# The key of the information line with the time a recipe takes.
TIME = "time"
# The key of the information line with the groups a recipe is in.
TAGS = "tags"


def read_servings(value):
    """Return the number of servings written as value, or None if it is none."""
    return int(value) if re.fullmatch(WHOLE_PATTERN, value) else None


# The keys of the information lines. Each reader gets the value without outer
# blanks and returns what it stands for, or None if it has the wrong form.
# str() of that result is what `show` prints.
VALUE_READERS = {SERVES: read_servings, TIME: read_duration, TAGS: read_tags}


@dataclass
class Ingredient:
    name: Name
    amount: Fraction | None = None  # exact and above 0
    unit: str | None = None
    optional: bool = False
    line: int = field(default=0, compare=False)  # where it stands in the text


@dataclass
class Reference(Ingredient):
    """Another recipe as an ingredient: its title and the needed servings."""

    # The recipe of that title, set after the whole text has been read.
    recipe: "Recipe | None" = field(default=None, compare=False, repr=False)


@dataclass
class Recipe:
    title: Name | None  # None only if the title line is wrong
    ingredients: list[Ingredient] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)  # as written
    # Where each of the steps stands in the text.
    step_lines: list[int] = field(default_factory=list, compare=False)
    # Value by key; a dict keeps the order of the text.
    information: dict[str, object] = field(default_factory=dict)
    # Whether an ingredient or step line, right or wrong, has stood in it.
    has_body: bool = field(default=False, compare=False)

    @property
    def printed_steps(self):
        """The steps with their braces filled in from the ingredients."""
        return [filled_in(step, self.ingredients) for step in self.steps]

    @property
    def tags(self):
        """The tags of the recipe, none without a tags line."""
        return self.information.get(TAGS, ())

    @property
    def used_recipes(self):
        """The recipes that its references are linked to."""
        return [
            item.recipe
            for item in self.ingredients
            if isinstance(item, Reference) and item.recipe is not None
        ]


@dataclass
class Contents:
    """What a text holds: its recipes and its lines at home, in text order."""

    recipes: list[Recipe] = field(default_factory=list)
    # "?" and "@" mean nothing in these lines: none is optional or a Reference.
    at_home: list[Ingredient] = field(default_factory=list)


def parse(text):
    """Return the recipes of the text, as read_contents does."""
    return read_contents(text).recipes


def read_contents(text, every_wrong_line=False):
    """Return the Contents of the text.

    A text with wrong lines raises RecipeError for the first of them, or with
    every_wrong_line EveryRecipeError for all of them.
    """
    contents, errors = Contents(), []
    for number, line in enumerate(text.split("\n"), start=1):
        line = line.strip(BLANKS)
        if not line:
            continue
        try:
            _add_line(contents, number, line)
        except RecipeError as error:
            errors.append(error)
    errors.extend(_link_references(contents.recipes))
    # Only linking shows which ingredient lines are right.
    wrong_lines = {error.line_number for error in errors}
    errors.extend(_check_steps(contents.recipes, wrong_lines))
    errors.sort(key=lambda error: error.line_number)
    if errors:
        raise EveryRecipeError(errors) if every_wrong_line else errors[0]
    return contents


def _link_references(recipes):
    """Link each reference to its recipe and return the errors of those lines."""
    references = _references(recipes)
    errors = _link_to_titles(recipes, [reference for _, reference in references])
    # Only now are all links there; a wrong line has none and closes no circle.
    errors.extend(
        RecipeError(reference.line, "circular recipe")
        for recipe, reference in references
        if reference.recipe is not None and _leads_to(reference.recipe, recipe)
    )
    return errors


def _references(recipes):
    """Each reference, with the recipe it stands in."""
    return [
        (recipe, item)
        for recipe in recipes
        for item in recipe.ingredients
        if isinstance(item, Reference)
    ]


def _link_to_titles(recipes, references):
    by_title = {recipe.title: recipe for recipe in recipes if recipe.title is not None}
    errors = []
    for reference in references:
        try:
            reference.recipe = _referred_recipe(by_title, reference)
        except RecipeError as error:
            errors.append(error)
    return errors


def _referred_recipe(by_title, reference):
    recipe = by_title.get(reference.name)
    if recipe is None:
        raise RecipeError(reference.line, "unknown recipe")
    # A serves line with a bad value is stored as None.
    if recipe.information.get(SERVES) is None:
        raise RecipeError(reference.line, "no serves")
    return recipe


def _leads_to(start, goal):
    """Whether start is the goal or uses it, directly or through others."""
    seen, pending = set(), [start]
    while pending:
        recipe = pending.pop()
        if recipe is goal:
            return True
        if id(recipe) not in seen:
            seen.add(id(recipe))
            pending.extend(recipe.used_recipes)
    return False


def _check_steps(recipes, wrong_lines):
    """Return the errors of the steps that name no right ingredient line."""
    errors = []
    for recipe in recipes:
        known = {
            item.name for item in recipe.ingredients if item.line not in wrong_lines
        }
        errors.extend(
            RecipeError(number, "unknown ingredient")
            for number, step in zip(recipe.step_lines, recipe.steps)
            if not known.issuperset(named_ingredients(step))
        )
    return errors


# A wrong line raises RecipeError. It still counts as standing where it stands,
# which is noted before the error is raised; what it says is not kept.


def _add_line(contents, number, line):
    if line[0] not in MARKS:
        _add_information(contents.recipes, number, line)
    elif line[0] == TITLE:
        _add_recipe(contents.recipes, number, line)
    elif line[0] == AT_HOME:
        _add_at_home(contents, number, line)
    else:
        _add_to_body(contents.recipes, number, line)


def _add_at_home(contents, number, line):
    text = _marked_text(number, line)
    # Any title line, right or wrong, has started a recipe.
    if contents.recipes:
        raise RecipeError(number, "too late")
    contents.at_home.append(_parse_at_home(number, text))


def _add_recipe(recipes, number, line):
    recipe = Recipe(title=None)
    recipes.append(recipe)
    title = Name(_marked_text(number, line))
    if any(earlier.title == title for earlier in recipes):
        raise RecipeError(number, "duplicate title")
    recipe.title = title


def _add_to_body(recipes, number, line):
    """Add an ingredient or step line to the last recipe."""
    if recipes:
        recipes[-1].has_body = True
    text = _marked_text(number, line)
    if not recipes:
        raise RecipeError(number, "no recipe yet")
    if line[0] == INGREDIENT:
        recipes[-1].ingredients.append(_parse_ingredient(number, text))
    else:
        recipes[-1].steps.append(text)
        recipes[-1].step_lines.append(number)


def _add_information(recipes, number, line):
    """Add a line without a mark, which has to be `<key>: <value>`."""
    key, value = _split_information(number, line)
    if not recipes:
        raise RecipeError(number, "no recipe yet")
    recipe = recipes[-1]
    if recipe.has_body:
        raise RecipeError(number, "too late")
    if key in recipe.information:
        raise RecipeError(number, "given twice")
    # A bad value is stored as None: the key has been given.
    recipe.information[key] = VALUE_READERS[key](value)
    if recipe.information[key] is None:
        raise RecipeError(number, "bad value")


def _split_information(number, line):
    """Split a line without outer blanks into its key and its value."""
    key, colon, value = line.partition(":")
    key = key.rstrip(BLANKS)
    if not colon or key not in VALUE_READERS:
        raise RecipeError(number, "unknown line")
    return key, value.lstrip(BLANKS)


def _marked_text(number, line):
    """Return what follows the mark of a marked line without outer blanks."""
    text = line[1:].lstrip(BLANKS)
    if not text:
        raise RecipeError(number, "missing text")
    return text


def _parse_ingredient(number, text):
    """Read the text of an ingredient line: a name, perhaps with an amount.

    A "?" at its end makes the ingredient optional.
    """
    unmarked = text.removesuffix("?")
    optional = unmarked != text
    name, rest = _split_at_colon(unmarked.rstrip(BLANKS))
    is_reference = name.startswith(REFERENCE)
    if is_reference:
        name = name.removeprefix(REFERENCE).lstrip(BLANKS)
    _require_name(number, name)
    amount, unit = _parse_amount_and_unit(number, rest)
    # A reference needs an amount, which counts servings and so has no unit.
    if is_reference and (amount is None or unit is not None):
        raise RecipeError(number, "bad amount")
    kind = Reference if is_reference else Ingredient
    return kind(Name(name), amount, unit, optional=optional, line=number)


def _parse_at_home(number, text):
    """Read the text of a line at home: a name, perhaps with an amount."""
    name, rest = _split_at_colon(text)
    _require_name(number, name)
    amount, unit = _parse_amount_and_unit(number, rest)
    return Ingredient(Name(name), amount, unit, line=number)


def _split_at_colon(text):
    """Return the name and what follows the colon, None without a colon."""
    name, colon, rest = text.partition(":")
    return name.rstrip(BLANKS), rest if colon else None


def _require_name(number, name):
    if not name:
        raise RecipeError(number, "missing name")


def _parse_amount_and_unit(number, text):
    """Read what follows the colon of an ingredient; None stands for no colon."""
    if text is None:
        return None, None
    match = AMOUNT_AND_UNIT.fullmatch(text)
    if not match:
        raise RecipeError(number, "bad amount")
    written, unit = match.groups()
    amount = amount_value(written)
    if not amount:
        raise RecipeError(number, "bad amount")
    return amount, unit
