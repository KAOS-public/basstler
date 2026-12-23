"""Command line: python3 main.py <command>, with recipes on standard input.

"buy" leaves optional ingredients out, "buy --all" counts them too.
"buy" also takes away what is at home, and "stock" lists what is at home.
"plan <title>=<servings> ..." is "buy" for those recipes and servings only.
"check" reports every wrong line, the other commands only the first.
Every command also takes "--only <title>", to answer for that recipe alone.
"""

import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from itertools import chain, repeat

from amounts import BLANKS, format_amount
from durations import format_duration
from expansion import expanded_ingredients
from names import first_spellings, line_order, name_key, tidy_name
from recipe_json import write_json
from recipes import (
    INFORMATION_WRITERS,
    INGREDIENT,
    OPTIONAL,
    REFERENCE,
    STEP,
    TITLE,
    RecipeError,
    read_contents,
    read_servings,
)
from scaling import scale_recipe
from shopping import shopping_list, stock_list
from steps import printed_steps
from tags import count_tags, tagged_recipes

# Bytes that are not UTF-8 pass through unchanged.
ENCODING, ERRORS = "utf-8", "surrogateescape"

# The argument of "buy" that makes it count optional ingredients too.
ALL = "--all"

# The argument after this one is the title of the only recipe to answer for.
ONLY = "--only"


class UsageError(Exception):
    """The call is wrong."""


class CannotError(Exception):
    """The text lacks what the call needs."""


@dataclass
class Command:
    # Takes the recipes to answer for, what is at home if takes_home is true, all
    # recipes if takes_book is true, and the argument values. Returns the lines to
    # print.
    action: Callable
    # One reader per argument: returns its value or raises UsageError.
    readers: tuple[Callable, ...] = ()
    # How many of the last arguments may be left out.
    may_omit: int = 0
    # Whether the last argument may be repeated any number of times.
    repeats_last: bool = False
    # Whether every wrong line of the text is reported, not only the first.
    reports_all_errors: bool = False
    # Whether the action is told what is at home.
    takes_home: bool = False
    # Whether the action is told all recipes, to look up those that it names.
    takes_book: bool = False


def check(recipes):
    return ["ok"]


def titles(recipes):
    return [recipe.title for recipe in recipes]


def show(recipes):
    lines = []
    for recipe in recipes:
        if lines:
            lines.append("")
        lines.extend(_recipe_lines(recipe))
    return lines


def scale(recipes, servings):
    for recipe in recipes:
        _check_serves(recipe)
    return show([scale_recipe(recipe, servings) for recipe in recipes])


def list_times(recipes):
    timed = [
        (recipe.title, recipe.information["time"])
        for recipe in recipes
        if "time" in recipe.information
    ]
    if timed:
        timed.append(("total", sum(duration for _, duration in timed)))
    return [f"{label}: {format_duration(duration)}" for label, duration in timed]


def _recipe_lines(recipe):
    information = [
        f"{key}: {INFORMATION_WRITERS[key](value)}"
        for key, value in recipe.information.items()
    ]
    ingredients = [
        f"{INGREDIENT} {_ingredient_text(ingredient)}"
        for ingredient in recipe.ingredients
    ]
    steps = [f"{STEP} {step}" for step in printed_steps(recipe)]
    return [f"{TITLE} {recipe.title}", *information, *ingredients, *steps]


def _ingredient_text(ingredient):
    text = _name_and_amount(ingredient)
    return f"{text} {OPTIONAL}" if ingredient.optional else text


def _name_and_amount(ingredient):
    mark = "" if ingredient.recipe is None else REFERENCE
    name = f"{mark}{ingredient.name}"
    if ingredient.amount is None:
        return name
    amount = f"{name}: {format_amount(ingredient.amount)}"
    return f"{amount} {ingredient.unit}" if ingredient.unit else amount


def list_names(recipes):
    # A name that is written in several ways is printed as it stands first.
    spellings = first_spellings(item.name for item in expanded_ingredients(recipes))
    return sorted(spellings.values(), key=line_order)


def buy(recipes, at_home, with_optional=False):
    return _list_lines(shopping_list(recipes, with_optional, at_home))


def plan(recipes, at_home, book, *wanted):
    """Return the shopping list for the wanted (title, servings) pairs."""
    servings = _servings_by_recipe(book, wanted)
    # In the order of the text, as for "buy"; --only may leave some out.
    planned = [recipe for recipe in recipes if id(recipe) in servings]
    times = {
        id(recipe): Fraction(servings[id(recipe)], recipe.information["serves"])
        for recipe in planned
    }
    return _list_lines(shopping_list(planned, at_home=at_home, times=times))


def _servings_by_recipe(book, wanted):
    """Return by the id of each named recipe the sum of its wanted servings."""
    by_key = {name_key(recipe.title): recipe for recipe in book}
    servings = Counter()
    for title, number in wanted:
        recipe = _find_recipe(by_key, title)
        _check_serves(recipe)
        servings[id(recipe)] += number
    return servings


def _find_recipe(by_key, title):
    recipe = by_key.get(name_key(title))
    if recipe is None:
        raise CannotError(f"no recipe {tidy_name(title)}")
    return recipe


def _check_serves(recipe):
    if "serves" not in recipe.information:
        raise CannotError(f"no serves in {recipe.title}")


def _list_lines(ingredients):
    return [_ingredient_text(ingredient) for ingredient in ingredients]


def stock(recipes, at_home):
    # What is at home belongs to no recipe.
    return _list_lines(stock_list(at_home))


def list_tags(recipes):
    return [f"{tag}: {count}" for tag, count in count_tags(recipes)]


def list_tagged(recipes, tag):
    return titles(tagged_recipes(recipes, tag))


def export(recipes):
    # An empty array is a line too, so that "nothing" is never printed.
    return [write_json(recipes)]


def _servings_argument(word):
    servings = read_servings(word)
    if servings is None:
        raise UsageError("bad servings")
    return servings


def _planned_argument(word):
    """Return the title and the servings of "<title>=<servings>"."""
    # A title may contain "=", servings cannot: the last one separates.
    title, separator, written = word.rpartition("=")
    if not separator or not title.strip(BLANKS):
        raise UsageError("bad argument")
    return title, _servings_argument(written)


def _all_argument(word):
    if word != ALL:
        raise UsageError("bad argument")
    return True


COMMANDS = {
    "check": Command(check, reports_all_errors=True),
    "titles": Command(titles),
    "show": Command(show),
    "names": Command(list_names),
    "buy": Command(buy, (_all_argument,), may_omit=1, takes_home=True),
    "plan": Command(
        plan,
        (_planned_argument,),
        repeats_last=True,
        takes_home=True,
        takes_book=True,
    ),
    "stock": Command(stock, takes_home=True),
    "time": Command(list_times),
    "scale": Command(scale, (_servings_argument,)),
    "json": Command(export),
    "tags": Command(list_tags),
    # Every word is a tag to look for, even one that no recipe can have.
    "tagged": Command(list_tagged, (str,)),
}


def take_only(arguments):
    """Return the title given with --only, or None, and the other arguments."""
    words = iter(arguments)
    given, others = [], []
    for word in words:
        if word == ONLY:
            # A title that is missing counts as empty: both are bad.
            given.append(next(words, ""))
        else:
            others.append(word)
    _check_titles(given)
    return (given[0] if given else None), others


def _check_titles(given):
    if not all(title.strip(BLANKS) for title in given):
        raise UsageError("missing title")
    if len(given) > 1:
        raise UsageError(f"{ONLY} given twice")


def read_call(arguments):
    """Return the command and its argument values, or raise UsageError."""
    if not arguments:
        raise UsageError("missing command")
    name, *words = arguments
    if name not in COMMANDS:
        raise UsageError(f"unknown command {name}")
    command = COMMANDS[name]
    _check_count(words, command)
    readers = command.readers
    if command.repeats_last:
        readers = chain(readers, repeat(readers[-1]))
    return command, [read(word) for read, word in zip(readers, words)]


def _check_count(words, command):
    most = len(command.readers)
    if len(words) > most and not command.repeats_last:
        raise UsageError("too many arguments")
    if len(words) < most - command.may_omit:
        raise UsageError("missing argument")


def _select(recipes, only):
    """Return the recipes to answer for: all of them if only is None."""
    if only is None:
        return recipes
    key = name_key(only)
    selected = [recipe for recipe in recipes if name_key(recipe.title) == key]
    if not selected:
        raise CannotError(f"no recipe {tidy_name(only)}")
    return selected


def run(command, values, only, text):
    """Return the lines to print and the exit code."""
    try:
        # A command returns no lines if there is nothing to list.
        contents = read_contents(text)
        recipes = _select(contents.recipes, only)
        home = [contents.at_home] if command.takes_home else []
        book = [contents.recipes] if command.takes_book else []
        return command.action(recipes, *home, *book, *values) or ["nothing"], 0
    except RecipeError as error:
        return error.lines if command.reports_all_errors else error.lines[:1], 1
    except CannotError as error:
        return [f"cannot: {error}"], 3


def main(arguments):
    try:
        only, others = take_only(arguments)
        command, values = read_call(others)
    except UsageError as error:
        _write(sys.stderr, [f"usage: {error}"])
        return 2
    text = sys.stdin.buffer.read().decode(ENCODING, ERRORS)
    lines, code = run(command, values, only, text)
    _write(sys.stdout, lines)
    return code


def _write(stream, lines):
    output = "".join(f"{line}\n" for line in lines)
    stream.buffer.write(output.encode(ENCODING, ERRORS))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
