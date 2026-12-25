"""Reading the arguments and producing the output."""
from dataclasses import dataclass
from typing import Callable

from club import reports
from club.errors import Refusal, UsageError
from club.reading import read_club

USAGE = "usage: main.py <command>"
OPTIONS_WITH_VALUE = {"--group"}


@dataclass(frozen=True)
class Command:
    report: Callable
    arguments: int = 0
    options: frozenset = frozenset()


TABLE = frozenset({"--csv", "--force"})
AMOUNTS = TABLE | {"--group"}

COMMANDS = {
    "check": Command(reports.check),
    "print": Command(reports.print_file, options=frozenset({"--force"})),
    "roster": Command(reports.roster, 1, TABLE),
    "groups": Command(reports.groups, options=TABLE),
    "bill": Command(reports.bill, 1, AMOUNTS),
    "due": Command(reports.due, 1, AMOUNTS),
    "show": Command(reports.show, 1, TABLE),
    "years": Command(reports.years, options=TABLE),
}


def option_value(name, remaining):
    """The value of an option: the next argument, if the option takes one."""
    if name not in OPTIONS_WITH_VALUE:
        return True
    value = next(remaining, None)
    if value is None or value.startswith("--"):
        raise UsageError
    return value


def split_arguments(argv):
    """The plain arguments and the options with their values."""
    plain, options = [], {}
    remaining = iter(argv)
    for argument in remaining:
        if not argument.startswith("--"):
            plain.append(argument)
        elif argument in options:
            raise UsageError
        else:
            options[argument] = option_value(argument, remaining)
    return plain, options


def parse_arguments(argv):
    plain, options = split_arguments(argv)
    command = COMMANDS.get(plain[0]) if plain else None
    if command is None or len(plain) != command.arguments + 1:
        raise UsageError
    if not options.keys() <= command.options:
        raise UsageError
    return command, plain[1:], options


def format_row(row, csv):
    if not csv:
        return " | ".join(row)
    return ",".join(f'"{field}"' if "," in field else field for field in row)


def answer(command, club, arguments, options):
    """The output lines of a command and its exit code."""
    group = {"group": options["--group"]} if "--group" in options else {}
    try:
        rows = command.report(club, *arguments, **group)
    except Refusal as refusal:
        return [str(refusal)], 1
    lines = [format_row(row, "--csv" in options) for row in rows]
    return lines or ["none"], 0


def run(argv, read_text):
    """All output lines and the exit code; the file is read only if needed."""
    try:
        command, arguments, options = parse_arguments(argv)
    except UsageError:
        return [USAGE], 2
    club, errors = read_club(read_text())
    if not errors:
        return answer(command, club, arguments, options)
    if "--force" not in options:
        return errors, 1
    lines, _ = answer(command, club, arguments, options)
    return errors + lines, 1
