"""Command line, from stdin to stdout.

    python3 main.py render [--width N] [--page N]
    python3 main.py outline [--width N]
"""

import sys

from errors import TextError
from options import ArgumentError, number_between, read_options
from outline import outline
from render import render

WIDTH = number_between(20, 200)
# Each command with its option table (see options.py).
COMMANDS = {
    "render": (
        render,
        {
            "--width": WIDTH,
            "--page": number_between(10, 200),
        },
    ),
    "outline": (outline, {"--width": WIDTH}),
}
TEXT_EXIT_CODE = 1
USAGE_EXIT_CODE = 2


def report(error):
    """Print the one line about wrong arguments and return the exit code."""
    print(f"error: {error}")
    return USAGE_EXIT_CODE


def run_command(command, options):
    """Print what `command` makes of stdin, or the one line about its error."""
    try:
        output = command(sys.stdin.read(), **options)
    except TextError as error:
        print(error)
        return TEXT_EXIT_CODE
    sys.stdout.write(output)
    return 0


def main(arguments):
    if not arguments or arguments[0] not in COMMANDS:
        return report("usage")
    command, readers = COMMANDS[arguments[0]]
    try:
        options = read_options(arguments[1:], readers)
    except ArgumentError as error:
        return report(error)
    return run_command(command, options)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
