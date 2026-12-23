"""Command line: python3 main.py <command>, with recipes on standard input.

With `--only <title>` among the arguments, every command gets this recipe alone.
"""

import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from fractions import Fraction

from amounts import format_amount
from durations import Duration
from errors import CannotError, CommandError, UsageError
from expansion import gathered_ingredients, multiplied, once
from json_text import recipes_json
from names import Name
from recipes import (
    INGREDIENT,
    REFERENCE,
    SERVES,
    STEP,
    TIME,
    TITLE,
    Ingredient,
    Reference,
    read_contents,
    read_servings,
)
from units import in_fitting_unit, in_small_unit

ONLY = "--only"
ALL = "--all"


def check(recipes):
    return ["ok"]


def titles(recipes):
    return [str(recipe.title) for recipe in recipes]


def show(recipes):
    lines = []
    for recipe in recipes:
        if lines:
            lines.append("")
        lines.extend(_recipe_lines(recipe))
    return lines


def scale(recipes, servings):
    return show([_scaled(recipe, servings) for recipe in recipes])


@dataclass(frozen=True)
class Wanted:
    """A recipe that the call names, and for how many servings it is wanted."""

    title: Name
    servings: int


def ingredient_names(recipes):
    # A dict keeps the spelling that was put in first.
    ingredients = gathered_ingredients(once(recipes))
    found = dict.fromkeys(item.name for item in ingredients)
    return [str(name) for name in _sorted_names(found)]


def shopping_list(recipes, at_home, with_optional=False):
    ingredients = gathered_ingredients(once(recipes))
    if not with_optional:
        ingredients = _without_optional(ingredients)
    return _buy_lines(ingredients, at_home)


def plan(recipes, at_home, *wanted):
    ingredients = gathered_ingredients(_wanted_portions(recipes, wanted))
    return _buy_lines(_without_optional(ingredients), at_home)


def stock(recipes, at_home):
    return _sum_lines(_home_sums(at_home))


def times(recipes):
    timed = [recipe for recipe in recipes if TIME in recipe.information]
    if not timed:
        return []
    total = Duration(sum(recipe.information[TIME].minutes for recipe in timed))
    return [
        *(f"{recipe.title}: {recipe.information[TIME]}" for recipe in timed),
        f"total: {total}",
    ]


def as_json(recipes):
    # Without recipes this is "[]", a line like any other, so not "nothing".
    return [recipes_json(recipes)]


def tag_counts(recipes):
    # A recipe has no tag twice, so this counts recipes. A Counter is a dict
    # and keeps the spelling that was put in first.
    counts = Counter(tag for recipe in recipes for tag in recipe.tags)
    return [f"{tag}: {counts[tag]}" for tag in _sorted_names(counts)]


def tagged(recipes, tag):
    return titles([recipe for recipe in recipes if tag in recipe.tags])


def _sorted_names(names):
    return sorted(names, key=lambda name: name.key)


def _wanted_portions(recipes, wanted):
    """The portions for what is wanted; the first faulty one raises CannotError."""
    by_title = {recipe.title: recipe for recipe in recipes}
    portions = []
    for item in wanted:
        if item.title not in by_title:
            raise _no_recipe(item.title)
        recipe = by_title[item.title]
        portions.append((recipe, _servings_factor(recipe, item.servings)))
    return portions


def _no_recipe(title):
    return CannotError(f"no recipe {title}")


def _without_optional(ingredients):
    return [item for item in ingredients if not item.optional]


def _buy_lines(ingredients, at_home):
    """The shopping list for the ingredients, without what is at home."""
    return _sum_lines(_still_needed(_sum_amounts(ingredients), at_home))


def _sum_amounts(ingredients):
    """Map each name to its sum per unit; the unit None stands for no unit.

    Units that belong together are added up in the small one. A name that never has an amount maps to an empty dict.
    """
    sums = {}
    for item in ingredients:
        # The key keeps the spelling of the first place, amount or not.
        by_unit = sums.setdefault(item.name, {})
        if item.amount is not None:
            amount, unit = in_small_unit(item.amount, item.unit)
            by_unit[unit] = by_unit.get(unit, 0) + amount
    return sums


def _home_sums(at_home):
    """Like _sum_amounts, but an empty dict means that there is always enough."""
    sums = _sum_amounts(at_home)
    for item in at_home:
        if item.amount is None:
            sums[item.name] = {}
    return sums


def _still_needed(needed, at_home):
    """The sums that are needed, without what is at home.

    Both are sums as _sum_amounts gives them. A name of which nothing has to be
    bought is left out.
    """
    home = _home_sums(at_home)
    still_needed = {}
    for name, by_unit in needed.items():
        if name not in home:
            still_needed[name] = by_unit
        # With enough of it at home the dict is empty.
        elif home[name]:
            remaining = _subtracted(by_unit, home[name])
            if remaining:
                still_needed[name] = remaining
    return still_needed


def _subtracted(by_unit, at_home):
    """What remains of the amounts of one name, per unit, leaving out nothing."""
    return {
        unit: amount - at_home.get(unit, 0)
        for unit, amount in by_unit.items()
        if amount > at_home.get(unit, 0)
    }


def _sum_lines(sums):
    """The printed lines of sums as _sum_amounts gives them, sorted."""
    return [
        _ingredient_text(item)
        for name in _sorted_names(sums)
        for item in _sum_items(name, sums[name])
    ]


def _sum_items(name, by_unit):
    """The lines of one name, as ingredients: without a unit first, then by unit.

    The unit that counts here is the printed one.
    """
    if not by_unit:
        return [Ingredient(name)]
    items = [
        Ingredient(name, *in_fitting_unit(amount, unit))
        for unit, amount in by_unit.items()
    ]
    return sorted(items, key=lambda item: item.unit or "")


def _scaled(recipe, servings):
    """A copy of the recipe with its amounts calculated for the servings."""
    factor = _servings_factor(recipe, servings)
    return replace(
        recipe,
        ingredients=[multiplied(item, factor) for item in recipe.ingredients],
        # A key that is there already keeps its place among the lines.
        information={**recipe.information, SERVES: servings},
    )


def _servings_factor(recipe, servings):
    """What the amounts of the recipe are multiplied by for the servings."""
    if SERVES not in recipe.information:
        raise CannotError(f"no {SERVES} in {recipe.title}")
    return Fraction(servings, recipe.information[SERVES])


def _recipe_lines(recipe):
    return [
        f"{TITLE} {recipe.title}",
        *(f"{key}: {value}" for key, value in recipe.information.items()),
        *(f"{INGREDIENT} {_ingredient_text(item)}" for item in recipe.ingredients),
        *(f"{STEP} {step}" for step in recipe.printed_steps),
    ]


def _ingredient_text(ingredient):
    """The ingredient as it stands after its mark, with tidy blanks."""
    text = _name_and_amount(ingredient)
    return f"{text} ?" if ingredient.optional else text


def _name_and_amount(ingredient):
    if ingredient.amount is None:
        return str(ingredient.name)
    mark = REFERENCE if isinstance(ingredient, Reference) else ""
    amount = format_amount(ingredient.amount)
    parts = [f"{mark}{ingredient.name}:", amount, ingredient.unit]
    return " ".join(part for part in parts if part)


def servings_argument(text):
    servings = read_servings(text)
    if servings is None:
        raise UsageError("bad servings")
    return servings


def all_argument(text):
    """Read the "--all" of `buy`; True stands for it."""
    if text != ALL:
        raise UsageError("bad argument")
    return True


def wanted_argument(text):
    """Read a `<title>=<servings>` of `plan`; the last "=" separates the two."""
    title, equals, servings = text.rpartition("=")
    name = Name(title)
    if not equals or not name.key:
        raise UsageError("bad argument")
    return Wanted(name, servings_argument(servings))


@dataclass(frozen=True)
class Command:
    """What a command does and which arguments it takes.

    make_lines gets the recipes, with takes_at_home then the lines at home, and
    one value per given argument. It returns the lines to print and prints
    nothing itself, so that a failure leaves no half result;
    it raises CannotError if the recipes lack what the call needs. For an empty
    list it returns no lines; run() then prints "nothing".

    With --only, make_lines gets that one recipe; its references stay linked to the
    others. A command whose arguments name recipes must then leave the others out
    and raise no CannotError for them: with names_recipes, each value is a Wanted,
    and those of other titles are not passed on.

    Each of argument_readers turns one argument into its value, or raises
    UsageError. An argument that is a name is read as a names.Name.
    optional_readers do the same for the arguments that may follow those and
    may be left out; make_lines has a default for each of them.
    With repeats_last_reader, any number of further arguments may follow, each
    read by the last reader.
    """

    make_lines: Callable[..., list[str]]
    argument_readers: tuple[Callable[[str], object], ...] = ()
    optional_readers: tuple[Callable[[str], object], ...] = ()
    # Whether a wrong text is answered with all its wrong lines, not the first.
    reports_every_wrong_line: bool = False
    takes_at_home: bool = False
    repeats_last_reader: bool = False
    names_recipes: bool = False


COMMANDS = {
    "check": Command(check, reports_every_wrong_line=True),
    "titles": Command(titles),
    "show": Command(show),
    "scale": Command(scale, (servings_argument,)),
    "names": Command(ingredient_names),
    "buy": Command(
        shopping_list, optional_readers=(all_argument,), takes_at_home=True
    ),
    "plan": Command(
        plan,
        (wanted_argument,),
        takes_at_home=True,
        repeats_last_reader=True,
        names_recipes=True,
    ),
    "stock": Command(stock, takes_at_home=True),
    "time": Command(times),
    "json": Command(as_json),
    "tags": Command(tag_counts),
    "tagged": Command(tagged, (Name,)),
}


def split_only(arguments):
    """Take each --only and the title after it out of the arguments.

    Return the title, or None without the option, and the other arguments.
    """
    titles, others = [], []
    remaining = iter(arguments)
    for argument in remaining:
        if argument == ONLY:
            # Whatever comes next is the title, even another "--only".
            titles.append(_read_only_title(next(remaining, "")))
        else:
            others.append(argument)
    if len(titles) > 1:
        raise UsageError(f"{ONLY} given twice")
    return (titles[0] if titles else None), others


def _read_only_title(text):
    title = Name(text)
    if not title.key:
        raise UsageError("missing title")
    return title


def read_call(arguments):
    """Return the command and the values of its arguments, or raise UsageError."""
    if not arguments:
        raise UsageError("missing command")
    name, *rest = arguments
    if name not in COMMANDS:
        raise UsageError(f"unknown command {name}")
    command = COMMANDS[name]
    _check_argument_count(command, len(rest))
    readers = _readers_for(command, len(rest))
    # The readers run from left to right: the first wrong argument is reported.
    values = [read(text) for read, text in zip(readers, rest)]
    return command, values


def _check_argument_count(command, count):
    needed = len(command.argument_readers)
    allowed = needed + len(command.optional_readers)
    if count > allowed and not command.repeats_last_reader:
        raise UsageError("too many arguments")
    if count < needed:
        raise UsageError("missing argument")


def _readers_for(command, count):
    """The readers for that many arguments, perhaps followed by unused ones."""
    readers = command.argument_readers + command.optional_readers
    if command.repeats_last_reader:
        readers += readers[-1:] * (count - len(readers))
    return readers


def _only_recipe(recipes, title):
    """Return a list of the one recipe with this title."""
    found = [recipe for recipe in recipes if recipe.title == title]
    if not found:
        raise _no_recipe(title)
    return found


def run(arguments):
    """Return the lines of the normal result, or raise CommandError."""
    # The order matters: a wrong call is reported before the text is read.
    title, arguments = split_only(arguments)
    command, values = read_call(arguments)
    # The whole text is read: wrong lines of other recipes are reported too.
    contents = read_contents(sys.stdin.read(), command.reports_every_wrong_line)
    recipes = contents.recipes
    if title is not None:
        recipes = _only_recipe(recipes, title)
        if command.names_recipes:
            values = [wanted for wanted in values if wanted.title == title]
    # The lines at home belong to no recipe: --only keeps them.
    inputs = [recipes, contents.at_home] if command.takes_at_home else [recipes]
    return command.make_lines(*inputs, *values) or ["nothing"]


def main(arguments):
    # Amounts may have any number of digits; Python would stop at 4300.
    sys.set_int_max_str_digits(0)
    sys.stdin.reconfigure(encoding="utf-8")
    # surrogateescape: an argument that is not UTF-8 is echoed byte for byte.
    sys.stdout.reconfigure(encoding="utf-8", errors="surrogateescape")
    try:
        lines, exit_code = run(arguments), 0
    except CommandError as error:
        lines, exit_code = [str(error)], error.exit_code
    print("\n".join(lines))
    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
