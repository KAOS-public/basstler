"""Reads recipes kept as plain text."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from fractions import Fraction

from amounts import WHOLE, read_number
from graph import circle_groups
from names import BLANKS, name_key, tidy_name
from steps import ingredients_by_key, referred_names
from tags import format_tags, read_tags
from times import TIME, format_time, read_time

TITLE_MARK = "#"
INGREDIENT_MARK = "-"
STEP_MARK = ">"
MARKS = (TITLE_MARK, INGREDIENT_MARK, STEP_MARK)
# Before the first title: what is at home.
HOME_MARK = "+"
NAME_END = ":"
KEY_END = ":"
# At the end of an ingredient line: the ingredient can be left out.
OPTIONAL_MARK = "?"
# At the start of an ingredient: it is another recipe.
RECIPE_MARK = "@"
DECIMAL = rf"(?:0|{WHOLE})\.[0-9]+"
FRACTION = rf"{WHOLE}/{WHOLE}"
# A decimal number, a fraction with or without a whole number before it, or a
# whole number. Of these only a decimal number can be written for zero.
NUMBER = rf"{DECIMAL}|(?:{WHOLE}[{BLANKS}]+)?{FRACTION}|{WHOLE}"
# What follows the colon: an amount and, if wanted, blanks and a unit.
AMOUNT = re.compile(rf"[{BLANKS}]*({NUMBER})(?:[{BLANKS}]+([a-z]+))?")
SERVES_KEY = "serves"
TIME_KEY = "time"
TAGS_KEY = "tags"


@dataclass(frozen=True)
class InfoKind:
    """How the value of an information line is read and printed."""

    # Turns the text of a value into the value that is kept, or into None if
    # the text is bad; and turns a kept value into its text.
    read: Callable[[str], object]
    write: Callable[[object], str]


def read_in_form(form, read):
    """Return a reader that reads only a text that has the form."""
    return lambda text: read(text) if form.fullmatch(text) else None


# The keys of information lines, each with its kind of value.
INFO_KINDS = {
    SERVES_KEY: InfoKind(read_in_form(re.compile(WHOLE), int), str),
    # A time is kept in minutes.
    TIME_KEY: InfoKind(read_in_form(TIME, read_time), format_time),
    # Tags are kept as a list, in the order of their line.
    TAGS_KEY: InfoKind(read_tags, format_tags),
}


@dataclass
class Ingredient:
    name: str
    # Exact: it is rounded only when printed.
    amount: Fraction | None = None
    unit: str | None = None
    optional: bool = False
    # Whether it is a recipe: the name is its title, the amount its servings.
    is_recipe: bool = False
    # That recipe, once the whole text has been read and the line is right.
    target: "Recipe | None" = None


# Each recipe is equal only to itself, so that it can be a node of a graph.
@dataclass(eq=False)
class Recipe:
    title: str
    # The value of each information line by its key, in text order.
    info: dict[str, object] = field(default_factory=dict)
    ingredients: list[Ingredient] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)


class Recipes(list):
    """The recipes of a text, with what its lines say is at home."""

    def __init__(self, recipes, at_home):
        super().__init__(recipes)
        # The ingredients of the home lines, in text order.
        self.at_home = at_home


class RecipeError(Exception):
    """A text has wrong lines."""

    def __init__(self, reports):
        super().__init__(reports)
        # One report for each wrong line, in text order.
        self.reports = reports


class LineError(Exception):
    """What is wrong with one line."""


@dataclass
class Draft:
    """A recipe being read, and what its lines, right or wrong, have given."""

    recipe: Recipe
    given_keys: set[str] = field(default_factory=set)
    # Whether an ingredient or a step line stands in it.
    has_parts: bool = False


@dataclass
class PartLine:
    """A right line that has added an ingredient or a step to a recipe."""

    number: int
    # The recipe that the line stands in.
    owner: Recipe
    # The ingredient, or the text of the step.
    part: Ingredient | str


def parse_recipes(source):
    """Return the recipes of the source in text order, or raise RecipeError."""
    drafts = []
    at_home = []
    # The number of each wrong line with what is wrong with it.
    errors = []
    part_lines = read_lines(source, drafts, at_home, errors)
    recipes = [draft.recipe for draft in drafts]
    # Recipe lines come first, as a step can only name a right one.
    errors.extend(link_recipes(recipes, recipe_lines(part_lines)))
    errors.extend(step_errors(part_lines))
    if errors:
        raise RecipeError(
            [f"line {number}: {error}" for number, error in sorted(errors)]
        )
    return Recipes(recipes, at_home)


def read_lines(source, drafts, at_home, errors):
    """Add each line to the drafts, to what is at home or to the errors.

    Return the lines that have added a part to a recipe.
    """
    # The keys of the titles so far, as no two recipes may have the same one.
    title_keys = set()
    part_lines = []
    for number, line in enumerate(source.split("\n"), start=1):
        content = line.strip(BLANKS)
        if content:
            try:
                part = add_line(drafts, title_keys, at_home, content)
            except LineError as error:
                errors.append((number, str(error)))
            else:
                if part is not None:
                    owner = drafts[-1].recipe
                    part_lines.append(PartLine(number, owner, part))
    return part_lines


def recipe_lines(part_lines):
    """Return the lines that name a recipe as an ingredient."""
    return [
        line
        for line in part_lines
        if isinstance(line.part, Ingredient) and line.part.is_recipe
    ]


def step_errors(part_lines):
    """Return an error for each step that names an unknown ingredient."""
    # The right ingredients of each recipe that has a step, by their keys.
    known = {}
    errors = []
    for line in part_lines:
        if isinstance(line.part, str):
            if line.owner not in known:
                known[line.owner] = right_ingredients(line.owner)
            names = referred_names(line.part)
            if any(name_key(n) not in known[line.owner] for n in names):
                errors.append((line.number, "unknown ingredient"))
    return errors


def right_ingredients(recipe):
    """Map the key of each name to the first right line of the recipe.

    The recipe lines must have been linked.
    """
    return ingredients_by_key(
        i for i in recipe.ingredients if i.target or not i.is_recipe
    )


def link_recipes(recipes, recipe_lines):
    """Give each right recipe line its target; return the errors of others."""
    # A recipe with a wrong title line has no title, so no line can name it.
    by_key = {name_key(r.title): r for r in recipes if r.title}
    errors = []
    linked = []
    for line in recipe_lines:
        target = by_key.get(name_key(line.part.name))
        if target is None:
            errors.append((line.number, "unknown recipe"))
        elif SERVES_KEY not in target.info:
            errors.append((line.number, f"no {SERVES_KEY}"))
        else:
            line.part.target = target
            linked.append(line)
    errors.extend(circle_errors(recipes, linked))
    return errors


def circle_errors(recipes, linked):
    """Return an error for each linked line that lies on a circle.

    Such a line is wrong, so it loses its target again.
    """
    graph = {recipe: [] for recipe in recipes}
    for line in linked:
        graph[line.owner].append(line.part.target)
    groups = circle_groups(graph)
    errors = []
    for line in linked:
        if groups[line.owner] is groups[line.part.target]:
            line.part.target = None
            errors.append((line.number, "circular recipe"))
    return errors


def add_line(drafts, title_keys, at_home, content):
    """Add one line, which has no blanks at its ends, to what has been read.

    Return the ingredient or the step text that the line has added to a
    recipe, or None.
    """
    mark = content[0]
    if mark in MARKS and mark != TITLE_MARK:
        return add_part(drafts, content)
    if mark == HOME_MARK:
        add_home_line(drafts, at_home, content)
    elif mark == TITLE_MARK:
        add_title(drafts, title_keys, content)
    else:
        add_info_line(drafts, content)
    return None


def add_title(drafts, title_keys, content):
    """Start a recipe and give it its title, which must not be taken yet."""
    # Even a wrong title line starts a new recipe.
    draft = Draft(Recipe(""))
    drafts.append(draft)
    text = split_line(content)[1]
    key = name_key(text)
    if key in title_keys:
        raise LineError("duplicate title")
    title_keys.add(key)
    draft.recipe.title = tidy_name(text)


def add_part(drafts, content):
    """Add an ingredient or a step to the recipe that it stands in."""
    # Even a wrong line makes later information lines come too late.
    if drafts:
        drafts[-1].has_parts = True
    mark, text = split_line(content)
    recipe = current_draft(drafts).recipe
    if mark == INGREDIENT_MARK:
        ingredient = parse_ingredient(text)
        recipe.ingredients.append(ingredient)
        return ingredient
    recipe.steps.append(text)
    return text


def add_home_line(drafts, at_home, content):
    """Add what a line says is at home; it must stand before all titles."""
    text = split_line(content)[1]
    # Every title line starts a draft, even a wrong one.
    if drafts:
        raise LineError("too late")
    # The marks of optional ingredients and recipes are part of the name.
    at_home.append(parse_plain_ingredient(text))


def add_info_line(drafts, content):
    """Add an information line to the recipe that it stands in."""
    key, value = split_info(content)
    draft = current_draft(drafts)
    if draft.has_parts:
        raise LineError("too late")
    if key in draft.given_keys:
        raise LineError("given twice")
    # A key with a bad value has been given too.
    draft.given_keys.add(key)
    read_value = INFO_KINDS[key].read(value)
    if read_value is None:
        raise LineError("bad value")
    draft.recipe.info[key] = read_value


def split_info(content):
    """Split a line without a mark into a known key and its value."""
    key, end, value = content.partition(KEY_END)
    key = key.rstrip(BLANKS)
    if not end or key not in INFO_KINDS:
        raise LineError("unknown line")
    return key, value.lstrip(BLANKS)


def current_draft(drafts):
    """Return the draft that a line after its title belongs to."""
    if not drafts:
        raise LineError("no recipe yet")
    return drafts[-1]


def split_line(content):
    """Split a line that starts with a mark into the mark and its text."""
    mark, text = content[0], content[1:].lstrip(BLANKS)
    if not text:
        raise LineError("missing text")
    return mark, text


def parse_ingredient(text):
    """Read the text of an ingredient line, which has no blanks at its ends."""
    optional = text.endswith(OPTIONAL_MARK)
    if optional:
        text = text.removesuffix(OPTIONAL_MARK).rstrip(BLANKS)
    return replace(parse_name_and_amount(text), optional=optional)


def parse_name_and_amount(text):
    """Read an ingredient without the mark that makes it optional."""
    if text.startswith(RECIPE_MARK):
        return parse_recipe_ingredient(text.removeprefix(RECIPE_MARK))
    return parse_plain_ingredient(text)


def parse_plain_ingredient(text):
    """Read a name and, if there is a colon, the amount that follows it."""
    name, colon, rest = split_name(text)
    if not colon:
        return Ingredient(name)
    return Ingredient(name, *parse_amount(rest))


def parse_recipe_ingredient(text):
    """Read what follows the mark of a recipe: its title and the servings."""
    # Without a colon nothing is left for the amount, which makes it bad.
    title, _, rest = split_name(text)
    amount, unit = parse_amount(rest)
    if unit:
        raise LineError("bad amount")
    return Ingredient(title, amount, is_recipe=True)


def split_name(text):
    """Split at the first colon: return the name, the colon and the rest."""
    name, colon, rest = text.partition(NAME_END)
    name = tidy_name(name)
    if not name:
        raise LineError("missing name")
    return name, colon, rest


def parse_amount(text):
    """Read what follows the colon: return the amount and the unit or None."""
    found = AMOUNT.fullmatch(text)
    if found:
        digits, unit = found.groups()
        amount = read_number(digits)
        if amount:
            return amount, unit
    raise LineError("bad amount")
