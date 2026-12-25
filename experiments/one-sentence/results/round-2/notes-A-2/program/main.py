"""Command line: python3 main.py <command>, with recipes on standard input.

Every command also accepts --only <title>, anywhere among its arguments.
"""

import re
import sys
from collections.abc import Callable
from typing import NamedTuple

from amounts import WHOLE, format_amount
from durations import format_duration
from errors import CommandError, TextError, UsageError
from expansion import expand
from gathering import gather, gather_stock, gathering_order
from json_output import format_json
from names import Name
from planning import plan_recipes
from recipes import (
    INFORMATION_KEYS,
    INGREDIENT,
    OPTIONAL,
    STEP,
    TIME,
    TITLE,
    parse,
)
from scaling import scale_recipes
from selection import select_recipes, take_only
from steps import filled_steps
from tags import count_tags, select_tagged


def check(recipes):
    return ["ok"]


def titles(recipes):
    return [recipe.title for recipe in recipes]


def show(recipes):
    lines = []
    for recipe in recipes:
        if lines:
            lines.append("")
        lines.extend(_show_recipe(recipe))
    return lines


def _show_recipe(recipe):
    return [
        f"{TITLE} {recipe.title}",
        *(_show_information(*each) for each in recipe.information.items()),
        *(f"{INGREDIENT} {_show_ingredient(each)}" for each in recipe.ingredients),
        *(f"{STEP} {step}" for step in filled_steps(recipe)),
    ]


def _show_information(key, value):
    return f"{key}: {INFORMATION_KEYS[key].write(value)}"


def _show_ingredient(ingredient):
    mark = f" {OPTIONAL}" if ingredient.optional else ""
    return _show_need(ingredient) + mark


def _show_need(ingredient):
    """Return the name and, if there is one, the amount with its unit."""
    if ingredient.amount is None:
        return ingredient.name
    amount = format_amount(ingredient.amount)
    quantity = " ".join(filter(None, (amount, ingredient.unit)))
    return f"{ingredient.name}: {quantity}"


def ingredient_names(recipes):
    # A dict keeps the spelling that comes first in the text.
    found = dict.fromkeys(each.name for each in expand(_all_ingredients(recipes)))
    return sorted(found, key=gathering_order)


def shopping_list(recipes, at_home, with_optional=False):
    needed = [
        ingredient
        for ingredient in expand(_all_ingredients(recipes))
        if with_optional or not ingredient.optional
    ]
    return [_show_ingredient(each) for each in gather(needed, at_home)]


def stock(recipes, at_home):
    return [_show_ingredient(each) for each in gather_stock(at_home)]


def _all_ingredients(recipes):
    """Return the ingredients of all recipes, in text order."""
    return [ingredient for recipe in recipes for ingredient in recipe.ingredients]


def plan(recipes, at_home, all_recipes, *requests):
    return shopping_list(plan_recipes(recipes, requests, all_recipes), at_home)


def times(recipes):
    """Return a line for each recipe with a time, and their sum if there are any."""
    timed = [recipe for recipe in recipes if TIME in recipe.information]
    lines = [_show_time(each.title, each.information[TIME]) for each in timed]
    if timed:
        total = sum(recipe.information[TIME] for recipe in timed)
        lines.append(_show_time("total", total))
    return lines


def _show_time(label, duration):
    return f"{label}: {format_duration(duration)}"


def scale(recipes, servings):
    return show(scale_recipes(recipes, servings))


def export(recipes):
    return [format_json(recipes)]


def tag_counts(recipes):
    return [f"{tag}: {count}" for tag, count in count_tags(recipes)]


def tagged(recipes, tag):
    return titles(select_tagged(recipes, tag))


def read_servings(written):
    if not re.fullmatch(WHOLE, written):
        raise UsageError("bad servings")
    return int(written)


def read_request(written):
    """Read "title=servings", where the last "=" separates the two."""
    # Without any "=", the title is empty.
    title, _, servings = written.rpartition("=")
    title = Name(title)
    if not title:
        raise UsageError("bad argument")
    return title, read_servings(servings)


def read_all_option(written):
    if written != "--all":
        raise UsageError("bad argument")
    return True


class Command(NamedTuple):
    """What a command does and which arguments it takes."""

    # Called with the recipes, what is at home if the command uses it, all
    # recipes if it looks up titles, and the read arguments; returns the lines
    # to print, an empty list if there are none.
    # Raises CannotError if the recipes lack what the call needs.
    action: Callable
    # One per argument: turns its string into a value or raises UsageError.
    readers: tuple = ()
    # How many of the last arguments may be left out.
    omissible: int = 0
    # Whether any number of further arguments is read like the last one.
    repeats_last: bool = False
    # Whether a wrong text is reported with all its wrong lines, not only one.
    reports_all_errors: bool = False
    uses_home: bool = False
    # Whether the command needs all recipes, also those that --only leaves out.
    looks_up_titles: bool = False


COMMANDS = {
    "check": Command(check, reports_all_errors=True),
    "titles": Command(titles),
    "show": Command(show),
    "names": Command(ingredient_names),
    "buy": Command(shopping_list, (read_all_option,), omissible=1, uses_home=True),
    "stock": Command(stock, uses_home=True),
    "plan": Command(
        plan,
        (read_request,),
        repeats_last=True,
        uses_home=True,
        looks_up_titles=True,
    ),
    "scale": Command(scale, (read_servings,)),
    "time": Command(times),
    "json": Command(export),
    "tags": Command(tag_counts),
    "tagged": Command(tagged, (Name,)),
}


def read_call(arguments):
    """Return the command and its argument values, or raise UsageError."""
    if not arguments:
        raise UsageError("missing command")
    name, *rest = arguments
    if name not in COMMANDS:
        raise UsageError(f"unknown command {name}")
    command = COMMANDS[name]
    return command, _read_arguments(command, rest)


def _read_arguments(command, arguments):
    readers = command.readers
    if command.repeats_last:
        readers += readers[-1:] * (len(arguments) - len(readers))
    if len(arguments) > len(readers):
        raise UsageError("too many arguments")
    if len(arguments) < len(readers) - command.omissible:
        raise UsageError("missing argument")
    return [read(argument) for read, argument in zip(readers, arguments)]


def _read_book(command, text):
    """Return the Book of the text, or raise TextError as the command reports it."""
    try:
        return parse(text)
    except TextError as error:
        raise error if command.reports_all_errors else error.first()


def _run(command, values, title, text):
    """Return the lines that the command prints for the text."""
    book = _read_book(command, text)
    recipes = select_recipes(book.recipes, title)
    home = [book.at_home] if command.uses_home else []
    all_recipes = [book.recipes] if command.looks_up_titles else []
    return command.action(recipes, *home, *all_recipes, *values)


def _use_utf8(stream):
    # surrogateescape hands any other bytes through unchanged.
    stream.reconfigure(encoding="utf-8", errors="surrogateescape", newline="\n")


def main(arguments):
    # Amounts may have any number of digits; Python would stop at 4300.
    sys.set_int_max_str_digits(0)
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        _use_utf8(stream)
    try:
        # The call is read first: its errors go before those of the text.
        title, arguments = take_only(arguments)
        command, values = read_call(arguments)
        lines = _run(command, values, title, sys.stdin.read())
    except CommandError as error:
        stream = sys.stderr if isinstance(error, UsageError) else sys.stdout
        print(error, file=stream)
        return error.exit_code
    # Every command with an empty list says so in the same way.
    print("\n".join(lines or ["nothing"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
