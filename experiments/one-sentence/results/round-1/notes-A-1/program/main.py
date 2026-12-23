"""Command line: python3 main.py <command>, with recipes on standard input."""

import os
import sys
from collections.abc import Callable
from typing import NamedTuple

from amounts import format_number, read_whole
from as_json import recipes_json
from errors import CommandError, TextError, UsageError
from gathering import ingredient_names, shopping_list, stock_list, tag_counts
from names import tidy_name
from planning import plan_recipe
from recipes import (
    INFORMATION_KEYS,
    INGREDIENT,
    KEY_END,
    NAME_END,
    OPTIONAL,
    STEP,
    TAGS,
    TIME,
    TITLE,
    parse,
)
from scaling import scale_recipes
from selection import select_recipes, take_only
from steps import filled_steps
from tags import has_tag
from times import format_time

ALL = "--all"


def check(recipes):
    return ["ok"]


def titles(recipes):
    return [recipe.title for recipe in recipes]


def show(recipes):
    lines = []
    for recipe in recipes:
        if lines:
            lines.append("")
        lines.extend(recipe_lines(recipe))
    return lines


def scale(recipes, servings):
    return show(scale_recipes(recipes, servings))


def time_list(recipes):
    """Return the time of each recipe that has one, and then their sum."""
    timed = [
        (recipe.title, recipe.information[TIME])
        for recipe in recipes
        if TIME in recipe.information
    ]
    if timed:
        timed.append(("total", sum(minutes for _, minutes in timed)))
    return [labelled(label, format_time(minutes)) for label, minutes in timed]


def labelled(label, value):
    return f"{label}{NAME_END} {value}"


def tag_list(recipes):
    return [labelled(tag, count) for tag, count in tag_counts(recipes)]


def tagged(recipes, tag):
    return titles(
        recipe for recipe in recipes if has_tag(recipe.information.get(TAGS, []), tag)
    )


def json_array(recipes):
    return [recipes_json(recipes)]


def recipe_lines(recipe):
    title = f"{TITLE} {recipe.title}"
    information = [
        f"{key}{KEY_END} {INFORMATION_KEYS[key].write(value)}"
        for key, value in recipe.information.items()
    ]
    ingredients = [ingredient_line(each) for each in recipe.ingredients]
    steps = [f"{STEP} {step}" for step in filled_steps(recipe)]
    return [title, *information, *ingredients, *steps]


def buy(recipes, at_home, with_optional=False):
    lines = shopping_list(recipes, at_home, with_optional)
    return [ingredient_text(each) for each in lines]


def plan(recipes, at_home, *wanted):
    return buy([plan_recipe(recipes, wanted)], at_home)


def stock(recipes, at_home):
    return [ingredient_text(each) for each in stock_list(at_home)]


def ingredient_line(ingredient):
    line = f"{INGREDIENT} {ingredient_text(ingredient)}"
    if ingredient.optional:
        line += f" {OPTIONAL}"
    return line


def ingredient_text(ingredient):
    """Return the name and, if there is one, the amount with its unit."""
    line = ingredient.mark + ingredient.name
    if ingredient.amount is not None:
        line = labelled(line, format_number(ingredient.amount))
    if ingredient.unit:
        line += f" {ingredient.unit}"
    return line


def read_servings(argument):
    servings = read_whole(argument)
    if servings is None:
        raise UsageError("bad servings")
    return servings


def read_wanted(argument):
    """Return the title and the servings of <title>=<servings>."""
    written, separator, servings = argument.rpartition("=")
    title = tidy_name(written)
    if not separator or not title:
        raise UsageError("bad argument")
    return title, read_servings(servings)


def read_all_option(argument):
    if argument != ALL:
        raise UsageError("bad argument")
    return True


class Command(NamedTuple):
    # Called with the recipes, what is at home if the command takes that,
    # and the argument values. Returns the lines to print, which may be
    # none, or raises CannotError.
    action: Callable
    # One reader for each argument the command needs, in order. A reader
    # returns the value of the argument, or raises UsageError.
    parameters: tuple = ()
    # Readers like these for the arguments that may follow, but need not.
    # The action has a default for each.
    optional_parameters: tuple = ()
    # Whether the last reader also reads every argument after its own.
    repeats_last_parameter: bool = False
    # Whether all wrong lines of a text are printed, not only the first.
    reports_all_wrong_lines: bool = False
    takes_at_home: bool = False


COMMANDS = {
    "check": Command(check, reports_all_wrong_lines=True),
    "titles": Command(titles),
    "show": Command(show),
    "names": Command(ingredient_names),
    "buy": Command(buy, optional_parameters=(read_all_option,), takes_at_home=True),
    "stock": Command(stock, takes_at_home=True),
    "plan": Command(
        plan, (read_wanted,), repeats_last_parameter=True, takes_at_home=True
    ),
    "scale": Command(scale, (read_servings,)),
    "time": Command(time_list),
    "json": Command(json_array),
    "tags": Command(tag_list),
    "tagged": Command(tagged, (tidy_name,)),
}


def read_call(arguments):
    """Return the command called and the values of its arguments."""
    if not arguments:
        raise UsageError("missing command")
    name, *rest = arguments
    if name not in COMMANDS:
        raise UsageError(f"unknown command {name}")
    command = COMMANDS[name]
    return command, read_arguments(command, rest)


def read_arguments(command, arguments):
    parameters = command.parameters + command.optional_parameters
    if command.repeats_last_parameter:
        parameters += parameters[-1:] * (len(arguments) - len(parameters))
    if len(arguments) > len(parameters):
        raise UsageError("too many arguments")
    if len(arguments) < len(command.parameters):
        raise UsageError("missing argument")
    return [read(argument) for read, argument in zip(parameters, arguments)]


def command_line_arguments():
    # Decoded like the input, so that names in both compare in any locale.
    return [
        os.fsencode(argument).decode("utf-8", "surrogateescape")
        for argument in sys.argv[1:]
    ]


def read_input():
    # Bytes in and out: text survives unchanged whatever the locale.
    return sys.stdin.buffer.read().decode("utf-8", "surrogateescape")


def write_lines(stream, lines):
    output = "".join(f"{line}\n" for line in lines)
    stream.buffer.write(output.encode("utf-8", "surrogateescape"))


def main(arguments):
    try:
        title, others = take_only(arguments)
        command, values = read_call(others)
        contents = parse(read_input())
        inputs = [select_recipes(contents.recipes, title)]
        if command.takes_at_home:
            inputs.append(contents.at_home)
        lines = command.action(*inputs, *values)
    except UsageError as error:
        write_lines(sys.stderr, [error])
        return error.exit_code
    except TextError as error:
        shown = None if command.reports_all_wrong_lines else 1
        write_lines(sys.stdout, error.wrong_lines[:shown])
        return error.exit_code
    except CommandError as error:
        write_lines(sys.stdout, [error])
        return error.exit_code
    write_lines(sys.stdout, lines or ["nothing"])
    return 0


if __name__ == "__main__":
    sys.exit(main(command_line_arguments()))
