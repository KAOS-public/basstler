"""Command line: python3 main.py <command> [argument ...], recipes on standard input.

The option --only <title> may stand anywhere among the arguments.
"""
import os
import sys
from collections import Counter
from dataclasses import dataclass
from typing import Callable

from errors import CommandError, TextError, UsageError
from gathering import gathered_order, in_stock, to_buy
from json_output import format_json
from names import Name
from nesting import needed_ingredients
from planning import planned_recipes, read_wish
from recipes import (
    INFORMATION_KEYS,
    INGREDIENT,
    OPTIONAL,
    REFERENCE,
    STEP,
    TAGS,
    TIME,
    TITLE,
    Reference,
    parse,
    read_servings,
)
from scaling import scale_recipe
from selection import select, take_only
from steps import filled_steps, format_measure
from times import format_time


def check(recipes):
    return ["ok"]


def titles(recipes):
    return [str(recipe.title) for recipe in recipes]


def show(recipes):
    lines = []
    for recipe in recipes:
        if lines:
            lines.append("")
        lines.extend(_tidy_lines(recipe))
    return lines


def scale(recipes, servings):
    return show([scale_recipe(recipe, servings) for recipe in recipes])


def time_list(recipes):
    timed = [recipe for recipe in recipes if TIME in recipe.information]
    if not timed:
        # Without a time there is no total either.
        return []
    lines = [_time_line(recipe.title, recipe.information[TIME]) for recipe in timed]
    total = sum(recipe.information[TIME] for recipe in timed)
    return [*lines, _time_line("total", total)]


def json_array(recipes):
    # One line even without recipes: "[]", not "nothing".
    return [format_json(recipes)]


def ingredient_names(recipes):
    # A dict keeps one of equal names, with the spelling that came first.
    found = dict.fromkeys(one.name for one in needed_ingredients(recipes, with_optional=True))
    return [str(name) for name in sorted(found, key=gathered_order)]


def shopping_list(recipes, at_home, with_optional=False):
    needed = needed_ingredients(recipes, with_optional)
    return _lines_to_buy(needed, at_home)


def plan(recipes, at_home, only, *wishes):
    named, times = planned_recipes(recipes, wishes, only)
    needed = needed_ingredients(named, with_optional=False, times_wanted=times)
    return _lines_to_buy(needed, at_home)


def stock(recipes, at_home):
    # What is at home belongs to no recipe, so --only changes nothing here.
    return [_tidy_ingredient(one) for one in in_stock(at_home)]


def tag_counts(recipes):
    # A recipe has no tag twice. A Counter keeps the first of equal keys.
    counts = Counter(tag for recipe in recipes for tag in _tags(recipe))
    return [f"{tag}: {counts[tag]}" for tag in sorted(counts, key=gathered_order)]


def tagged_titles(recipes, tag):
    return titles([recipe for recipe in recipes if tag in _tags(recipe)])


def _tags(recipe):
    return recipe.information.get(TAGS, ())


def _lines_to_buy(needed, at_home):
    return [_tidy_ingredient(one) for one in to_buy(needed, at_home)]


def _tidy_lines(recipe):
    yield f"{TITLE} {recipe.title}"
    for key, value in recipe.information.items():
        yield f"{key}: {INFORMATION_KEYS[key].write(value)}"
    for ingredient in recipe.ingredients:
        yield _ingredient_line(ingredient)
    for step in filled_steps(recipe):
        yield f"{STEP} {step}"


def _ingredient_line(ingredient):
    text = _tidy_ingredient(ingredient)
    if isinstance(ingredient, Reference):
        text = REFERENCE + text
    parts = [INGREDIENT, text]
    if ingredient.optional:
        parts.append(OPTIONAL)
    return " ".join(parts)


def _time_line(label, minutes):
    return f"{label}: {format_time(minutes)}"


def _tidy_ingredient(ingredient):
    measure = format_measure(ingredient)
    if not measure:
        return str(ingredient.name)
    return f"{ingredient.name}: {measure}"


def _servings_argument(argument):
    servings = read_servings(argument)
    if servings is None:
        raise UsageError("bad servings")
    return servings


def _all_argument(argument):
    """Read the argument that asks for the optional ingredients too."""
    if argument != "--all":
        raise UsageError("bad argument")
    return True


@dataclass(frozen=True)
class Command:
    """What a command does and which arguments it needs.

    function takes the recipes and one value per argument and returns the lines
    to print, none for an empty list; it raises CannotError if the recipes lack what the call needs.
    With --only, function gets just that recipe. A command whose arguments name
    recipes must then leave out the others it is asked for, without CannotError;
    with names_recipes, function gets the title after --only, or None, to do so.
    With uses_home, function gets what is at home after the recipes; the title
    of names_recipes follows that, and then the values.
    parameters holds one reader per argument, which turns the argument into its
    value or raises UsageError. optional_parameters holds the readers of the
    arguments that may follow these or be left out; function then uses its own
    defaults. With repeats_last, the last reader also reads all further arguments,
    however many there are.
    If the text is wrong, only the first wrong line is reported, unless
    reports_all_wrong_lines is set.
    """

    function: Callable
    parameters: tuple = ()
    optional_parameters: tuple = ()
    reports_all_wrong_lines: bool = False
    uses_home: bool = False
    names_recipes: bool = False
    repeats_last: bool = False


COMMANDS = {
    "check": Command(check, reports_all_wrong_lines=True),
    "titles": Command(titles),
    "show": Command(show),
    "names": Command(ingredient_names),
    "buy": Command(shopping_list, optional_parameters=(_all_argument,), uses_home=True),
    "stock": Command(stock, uses_home=True),
    "plan": Command(
        plan, (read_wish,), uses_home=True, names_recipes=True, repeats_last=True
    ),
    "time": Command(time_list),
    "scale": Command(scale, (_servings_argument,)),
    "json": Command(json_array),
    "tags": Command(tag_counts),
    # Every text is a fine tag to ask for, even one that no recipe can have.
    "tagged": Command(tagged_titles, (Name,)),
}


def run(arguments):
    """Return the lines to print, or raise CommandError."""
    # The whole call is judged before the text is read.
    title, others = take_only(arguments)
    command, values = _read_call(others)
    book = _read_book(command)
    inputs = [select(book.recipes, title)]
    if command.uses_home:
        inputs.append(book.at_home)
    if command.names_recipes:
        inputs.append(title)
    lines = list(command.function(*inputs, *values))
    # Every command says so when its list is empty.
    return lines or ["nothing"]


def _read_book(command):
    """Return what the text holds, or raise the errors the command reports."""
    try:
        return parse(_read_text())
    except TextError as error:
        if command.reports_all_wrong_lines:
            raise
        raise error.wrong_lines[0] from None


def _read_call(arguments):
    """Return the command and the values of its arguments."""
    if not arguments:
        raise UsageError("missing command")
    name, *rest = arguments
    if name not in COMMANDS:
        raise UsageError(f"unknown command {name}")
    command = COMMANDS[name]
    readers = _readers(command, len(rest))
    _check_count(rest, len(command.parameters), len(readers))
    return command, [read(one) for read, one in zip(readers, rest)]


def _readers(command, count):
    """Return the readers of the arguments the command takes, of count given."""
    readers = command.parameters + command.optional_parameters
    if command.repeats_last:
        readers += readers[-1:] * (count - len(readers))
    return readers


def _check_count(arguments, least, most):
    if len(arguments) > most:
        raise UsageError("too many arguments")
    if len(arguments) < least:
        raise UsageError("missing argument")


def _as_utf8(argument):
    """Read an argument like the text, so that names in both can be equal."""
    return os.fsencode(argument).decode("utf-8", errors="surrogateescape")


# Bytes in and out: UTF-8 whatever the locale, and no newline translation.
def _read_text():
    return sys.stdin.buffer.read().decode("utf-8", errors="surrogateescape")


def _write_lines(lines):
    output = "".join(f"{line}\n" for line in lines)
    sys.stdout.buffer.write(output.encode("utf-8", errors="surrogateescape"))


def main(arguments):
    try:
        lines, code = run(arguments), 0
    except CommandError as error:
        lines, code = error.lines, error.exit_code
    _write_lines(lines)
    return code


if __name__ == "__main__":
    sys.exit(main([_as_utf8(argument) for argument in sys.argv[1:]]))
