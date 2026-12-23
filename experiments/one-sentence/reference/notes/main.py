"""Checks a text of recipes and prints it in other forms."""

import sys
from fractions import Fraction

from book import key_of, tidy
from output import Totals, json_text, recipe_data, recipes_text
from quantities import parse_whole, time_text
from reader import Reader
from steps import Step, reached


class Failure(Exception):
    """An error that is printed instead of the result."""

    def __init__(self, text, code):
        super().__init__(text)
        self.text = text
        self.code = code


def wrong_call(message):
    return Failure(f"usage: {message}", 2)


def lacking(message):
    return Failure(f"cannot: {message}", 3)


def lines_text(lines):
    return "\n".join(lines) or "nothing"


class Command:
    """One command: how many arguments it takes and what it answers."""

    since = 1
    least = most = 0

    def __init__(self, arguments):
        """Take the arguments, whose number is already right."""

    def answer(self, book, recipes):
        """The output for the recipes that are asked for."""
        raise NotImplementedError


class Check(Command):
    def answer(self, book, recipes):
        return "ok"


class Titles(Command):
    def answer(self, book, recipes):
        return lines_text(recipe.title for recipe in recipes)


class Show(Command):
    since = Step.AMOUNTS

    def answer(self, book, recipes):
        return recipes_text(recipes)


class Names(Command):
    since = Step.LISTS

    def answer(self, book, recipes):
        found = [one for recipe in recipes for one in book.expanded(recipe)]
        spelling = {}
        for one in sorted(found, key=lambda one: one.line):
            spelling.setdefault(key_of(one.name), one.name)
        return lines_text(spelling[name] for name in sorted(spelling))


class Buy(Command):
    since = Step.BUY
    most = 1 if reached(Step.OPTIONAL) else 0

    def __init__(self, arguments):
        self.with_optional = bool(arguments)
        if arguments and arguments != ["--all"]:
            raise wrong_call("bad argument")

    def needs(self, book, recipes):
        """The ingredients to buy, before what is at home is taken away."""
        for recipe in recipes:
            yield from book.expanded(recipe, with_optional=self.with_optional)

    def answer(self, book, recipes):
        totals = Totals(self.needs(book, recipes))
        totals.subtract(Totals(book.stock))
        return totals.text()


class Scale(Command):
    since = Step.SCALE
    least = most = 1

    def __init__(self, arguments):
        self.servings = parse_whole(arguments[0])
        if not self.servings:
            raise wrong_call("bad servings")

    def answer(self, book, recipes):
        for recipe in recipes:
            if not recipe.serves:
                raise lacking(f"no serves in {recipe.title}")
        return recipes_text([recipe.scaled(self.servings) for recipe in recipes])


class Time(Command):
    since = Step.TIME

    def answer(self, book, recipes):
        times = [(one.title, one.information["time"]) for one in recipes if "time" in one.information]
        if times:
            times.append(("total", sum(minutes for _, minutes in times)))
        return lines_text(f"{title}: {time_text(minutes)}" for title, minutes in times)


class Json(Command):
    since = Step.JSON

    def answer(self, book, recipes):
        return json_text(list(map(recipe_data, recipes)))


class Tags(Command):
    since = Step.TAGS

    def answer(self, book, recipes):
        spelling, counts = {}, {}
        for recipe in recipes:
            for tag in recipe.information.get("tags", []):
                spelling.setdefault(key_of(tag), tag)
                counts[key_of(tag)] = counts.get(key_of(tag), 0) + 1
        return lines_text(f"{spelling[tag]}: {counts[tag]}" for tag in sorted(counts))


class Tagged(Command):
    since = Step.TAGS
    least = most = 1

    def __init__(self, arguments):
        self.tag = key_of(arguments[0])

    def answer(self, book, recipes):
        return lines_text(
            recipe.title
            for recipe in recipes
            if self.tag in map(key_of, recipe.information.get("tags", []))
        )


class Stock(Command):
    since = Step.STOCK

    def answer(self, book, recipes):
        return Totals(book.stock).text(amounts_win=False)


class Plan(Buy):
    since = Step.PLAN
    least = 1
    most = sys.maxsize

    def __init__(self, arguments):
        self.with_optional = False
        self.wanted = []
        for argument in arguments:
            title, _, servings = argument.rpartition("=")
            if not tidy(title):
                raise wrong_call("bad argument")
            if not parse_whole(servings):
                raise wrong_call("bad servings")
            self.wanted.append((tidy(title), int(servings)))

    def needs(self, book, recipes):
        chosen = []
        for title, servings in self.wanted:
            recipe = book.find(title)
            if not recipe:
                raise lacking(f"no recipe {title}")
            if not any(recipe is one for one in recipes):
                continue
            if not recipe.serves:
                raise lacking(f"no serves in {recipe.title}")
            chosen.append((recipe, Fraction(servings, recipe.serves)))
        for recipe, factor in chosen:
            yield from book.expanded(recipe, factor, with_optional=False)


COMMANDS = {
    "check": Check,
    "titles": Titles,
    "show": Show,
    "names": Names,
    "buy": Buy,
    "scale": Scale,
    "time": Time,
    "json": Json,
    "tags": Tags,
    "tagged": Tagged,
    "stock": Stock,
    "plan": Plan,
}


def take_only(arguments):
    """Split the arguments into the title given with ``--only`` and the rest."""
    titles, rest = [], []
    waiting = iter(arguments)
    for argument in waiting:
        if argument == "--only" and reached(Step.ONLY):
            titles.append(tidy(next(waiting, "")))
        else:
            rest.append(argument)
    if not all(titles):
        raise wrong_call("missing title")
    if len(titles) > 1:
        raise wrong_call("--only given twice")
    return (titles or [None])[0], rest


def parse_command(arguments):
    """The command that the arguments ask for."""
    if not arguments:
        raise wrong_call("missing command")
    name, *rest = arguments
    if name not in COMMANDS or not reached(COMMANDS[name].since):
        raise wrong_call(f"unknown command {name}")
    kind = COMMANDS[name]
    if len(rest) > kind.most:
        raise wrong_call("too many arguments")
    if len(rest) < kind.least:
        raise wrong_call("missing argument")
    return kind(rest)


def run(arguments, text):
    """The output of one call."""
    only, rest = take_only(arguments)
    command = parse_command(rest)
    book = Reader().read(text)
    if book.errors:
        lines = [f"line {number}: {book.errors[number]}" for number in sorted(book.errors)]
        shows_all = isinstance(command, Check) and reached(Step.ALL_ERRORS)
        raise Failure("\n".join(lines if shows_all else lines[:1]), 1)
    recipes = book.recipes
    if only:
        recipes = [recipe for recipe in recipes if recipe is book.find(only)]
        if not recipes:
            raise lacking(f"no recipe {only}")
    return command.answer(book, recipes)


def main():
    text = sys.stdin.buffer.read().decode("utf-8")
    code = 0
    try:
        output = run(sys.argv[1:], text)
    except Failure as failure:
        output, code = failure.text, failure.code
    sys.stdout.buffer.write(f"{output}\n".encode("utf-8"))
    return code


if __name__ == "__main__":
    sys.exit(main())
