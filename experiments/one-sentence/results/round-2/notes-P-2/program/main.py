"""Command line entry: python3 main.py <command>, recipes on standard input.

The option --only <title>, anywhere among the arguments, makes every command
answer for the recipe with this title alone. The command buy leaves optional
ingredients out, unless its argument is --all, and it takes away what is at
home. The command plan does what buy does without --all, for the recipes and
servings that its arguments name. The command stock lists what is at home. For
a recipe used as an ingredient, buy, plan and names list what that recipe
needs. Of a wrong text the
command check reports every wrong line, all other commands only the first one.
"""

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass

from amounts import format_amount
from as_json import recipes_json
from gathering import (
    all_names,
    needed_ingredients,
    recipes_tagged,
    shopping_list,
    stock_list,
    tag_counts,
)
from names import BLANKS, name_key, tidy_name
from recipes import (
    INFO_KINDS,
    INGREDIENT_MARK,
    KEY_END,
    NAME_END,
    OPTIONAL_MARK,
    RECIPE_MARK,
    SERVES_KEY,
    STEP_MARK,
    TIME_KEY,
    TITLE_MARK,
    RecipeError,
    parse_recipes,
)
from scaling import first_without_serves, scaled_recipe, serving_factor
from steps import filled_steps
from times import format_time

# Bytes that are not valid UTF-8 pass through unchanged.
ENCODING = "utf-8"
ENCODING_ERRORS = "surrogateescape"
ONLY_OPTION = "--only"
ALL_OPTION = "--all"
# Between the title and the servings in an argument of plan.
SERVINGS_MARK = "="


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


def names(recipes):
    return all_names(needed_ingredients(recipes))


def buy(recipes, at_home, count_optional=False):
    ingredients = needed_ingredients(recipes, count_optional)
    return shopping_texts(ingredients, at_home)


def plan(recipes, at_home, *wishes):
    """Return what to buy for wishes: pairs of a title and its servings."""
    factors = wanted_factors(recipes, wishes)
    # In text order, which decides how the names are spelled.
    named = [recipe for recipe in recipes if recipe in factors]
    ingredients = needed_ingredients(named, False, factors.__getitem__)
    return shopping_texts(ingredients, at_home)


def wanted_factors(recipes, wishes):
    """Map each wished recipe to the factor for all its wished servings."""
    by_key = {name_key(recipe.title): recipe for recipe in recipes}
    factors = {}
    # From left to right, so that the first faulty wish is reported.
    for title, servings in wishes:
        recipe = by_key.get(name_key(title))
        if recipe is None:
            raise no_recipe_error(title)
        if SERVES_KEY not in recipe.info:
            raise no_serves_error(recipe)
        factor = serving_factor(recipe, servings)
        factors[recipe] = factors.get(recipe, 0) + factor
    return factors


def shopping_texts(ingredients, at_home):
    return ingredient_texts(shopping_list(ingredients, at_home))


def stock(recipes, at_home):
    # What is at home belongs to no recipe, so --only changes nothing here.
    return ingredient_texts(stock_list(at_home))


def ingredient_texts(ingredients):
    return [ingredient_text(ingredient) for ingredient in ingredients]


def scale(recipes, servings):
    unknown = first_without_serves(recipes)
    if unknown:
        raise no_serves_error(unknown)
    return show([scaled_recipe(recipe, servings) for recipe in recipes])


def tags(recipes):
    return [f"{tag}: {count}" for tag, count in tag_counts(recipes)]


def tagged(recipes, tag):
    return titles(recipes_tagged(recipes, tag))


def time_list(recipes):
    """Return the time of each recipe that has one, then the sum of them."""
    timed = [recipe for recipe in recipes if TIME_KEY in recipe.info]
    if not timed:
        return []
    total = sum(recipe.info[TIME_KEY] for recipe in timed)
    return [
        *(time_line(recipe.title, recipe.info[TIME_KEY]) for recipe in timed),
        time_line("total", total),
    ]


def json_line(recipes):
    # One line even without recipes, so that run() never prints "nothing".
    return [recipes_json(recipes)]


def time_line(label, minutes):
    return f"{label}: {format_time(minutes)}"


def recipe_lines(recipe):
    return [
        f"{TITLE_MARK} {recipe.title}",
        *(info_line(key, value) for key, value in recipe.info.items()),
        *(ingredient_line(ingredient) for ingredient in recipe.ingredients),
        *(f"{STEP_MARK} {step}" for step in filled_steps(recipe)),
    ]


def info_line(key, value):
    return f"{key}{KEY_END} {INFO_KINDS[key].write(value)}"


def ingredient_line(ingredient):
    return f"{INGREDIENT_MARK} {ingredient_text(ingredient)}"


def ingredient_text(ingredient):
    """Write an ingredient as it stands after its mark."""
    text = ingredient.name
    if ingredient.is_recipe:
        text = f"{RECIPE_MARK}{text}"
    if ingredient.amount is not None:
        text += f"{NAME_END} {format_amount(ingredient.amount)}"
    if ingredient.unit:
        text += f" {ingredient.unit}"
    if ingredient.optional:
        text += f" {OPTIONAL_MARK}"
    return text


class UsageError(Exception):
    """The call is wrong."""


class CannotError(Exception):
    """Call and text are right, but the text lacks what the call needs."""


def no_recipe_error(title):
    return CannotError(f"no recipe {title}")


def no_serves_error(recipe):
    return CannotError(f"no {SERVES_KEY} in {recipe.title}")


def read_servings(argument):
    """Read a number of servings, written as in a serves line."""
    servings = INFO_KINDS[SERVES_KEY].read(argument)
    if servings is None:
        raise UsageError("bad servings")
    return servings


def read_wish(argument):
    """Read <title>=<servings>: return the title, as printed, and a number."""
    # The last mark separates, so a title may contain the mark.
    title, mark, servings = argument.rpartition(SERVINGS_MARK)
    title = tidy_name(as_text(title))
    if not mark or not title:
        raise UsageError("bad argument")
    return title, read_servings(servings)


def read_all(argument):
    """Read the option that makes buy count optional ingredients too."""
    if argument != ALL_OPTION:
        raise UsageError("bad argument")
    return True


def as_text(argument):
    """Decode an argument like the input, so that its bytes print unchanged."""
    return os.fsencode(argument).decode(ENCODING, ENCODING_ERRORS)


@dataclass(frozen=True)
class Command:
    # Takes the recipes, what is at home if takes_home says so, and the
    # values of the arguments; returns the lines.
    # No lines mean an empty list, for which run() prints a word of its own.
    action: Callable
    # One reader for each argument: returns its value or raises UsageError.
    parameters: tuple[Callable, ...] = ()
    # Readers of arguments that may be left out; they follow the others.
    optional_parameters: tuple[Callable, ...] = ()
    # Whether the last reader also reads any number of further arguments.
    repeats_last: bool = False
    # Whether all wrong lines of a text are reported, not only the first.
    reports_all_errors: bool = False
    takes_home: bool = False

    def reported(self, error):
        """Return the lines that this command prints for a wrong text."""
        return error.reports if self.reports_all_errors else error.reports[:1]


COMMANDS = {
    "check": Command(check, reports_all_errors=True),
    "titles": Command(titles),
    "show": Command(show),
    "names": Command(names),
    "buy": Command(buy, optional_parameters=(read_all,), takes_home=True),
    "stock": Command(stock, takes_home=True),
    "plan": Command(plan, (read_wish,), repeats_last=True, takes_home=True),
    "scale": Command(scale, (read_servings,)),
    "time": Command(time_list),
    "json": Command(json_line),
    "tags": Command(tags),
    "tagged": Command(tagged, (as_text,)),
}


def split_only(arguments):
    """Return the title after --only, or None, and all other arguments."""
    titles = []
    others = []
    remaining = iter(arguments)
    for argument in remaining:
        if argument == ONLY_OPTION:
            # Whatever follows is the title; an empty one stands for none.
            titles.append(next(remaining, ""))
        else:
            others.append(argument)
    return read_only_title(titles), others


def read_only_title(titles):
    """Return the one title that was given, as it is printed, or None."""
    if not all(title.strip(BLANKS) for title in titles):
        raise UsageError("missing title")
    if len(titles) > 1:
        raise UsageError(f"{ONLY_OPTION} given twice")
    return tidy_name(as_text(titles[0])) if titles else None


def read_call(arguments):
    """Return the command that is called and the values of its arguments."""
    if not arguments:
        raise UsageError("missing command")
    name, *rest = arguments
    if name not in COMMANDS:
        raise UsageError(f"unknown command {as_text(name)}")
    command = COMMANDS[name]
    return command, read_arguments(command, rest)


def read_arguments(command, arguments):
    """Check the number of arguments, then read them from left to right."""
    readers = command.parameters + command.optional_parameters
    if command.repeats_last:
        # A negative factor repeats nothing.
        readers += readers[-1:] * (len(arguments) - len(readers))
    if len(arguments) > len(readers):
        raise UsageError("too many arguments")
    if len(arguments) < len(command.parameters):
        raise UsageError("missing argument")
    return [read(argument) for read, argument in zip(readers, arguments)]


def chosen_recipes(recipes, title):
    """Return the recipes that a command answers for: all without a title."""
    if title is None:
        return recipes
    key = name_key(title)
    chosen = [r for r in recipes if name_key(r.title) == key]
    if not chosen:
        raise no_recipe_error(title)
    return chosen


def run(arguments):
    """Return the lines to print and the exit code."""
    try:
        # The call is read first: its errors come before those of the text.
        title, others = split_only(arguments)
        command, values = read_call(others)
        parsed = parse_recipes(read_input())
        recipes = chosen_recipes(parsed, title)
        if command.takes_home:
            values = [parsed.at_home, *values]
        return command.action(recipes, *values) or ["nothing"], 0
    except UsageError as error:
        return [f"usage: {error}"], 2
    except RecipeError as error:
        return command.reported(error), 1
    except CannotError as error:
        return [f"cannot: {error}"], 3


def read_input():
    # Read bytes, so that no line end is translated and no locale matters.
    return sys.stdin.buffer.read().decode(ENCODING, ENCODING_ERRORS)


def write_output(stream, lines):
    text = "".join(f"{line}\n" for line in lines)
    stream.buffer.write(text.encode(ENCODING, ENCODING_ERRORS))


def main(arguments):
    lines, exit_code = run(arguments)
    # A wrong call is reported on standard error, all else on standard output.
    write_output(sys.stderr if exit_code == 2 else sys.stdout, lines)
    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
