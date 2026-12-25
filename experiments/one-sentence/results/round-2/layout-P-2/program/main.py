"""Command line entry point: python3 main.py <command> [--option value]..."""

import os
import sys

from directives import TextError
from options import OptionError, number_between, read_options
from outline import outline
from render import render

WIDTH_OPTION = {"--width": number_between(20, 200)}
# Each command with its options.
COMMANDS = {
    "render": (render, {**WIDTH_OPTION, "--page": number_between(10, 200)}),
    "outline": (outline, WIDTH_OPTION),
}
USAGE_EXIT_CODE = 2
TEXT_EXIT_CODE = 1


def main(arguments):
    """Run the command named by the first argument and return the exit code."""
    if not arguments or arguments[0] not in COMMANDS:
        return report_error("usage")
    command, options = COMMANDS[arguments[0]]
    try:
        values = read_options(arguments[1:], options)
    except OptionError as error:
        return report_error(str(error))
    try:
        printed = command(sys.stdin.read(), **values)
    except TextError as error:
        sys.stdout.write(f"{error}\n")
        return TEXT_EXIT_CODE
    sys.stdout.write(printed)
    return 0


def report_error(message):
    """Print the message as one line and return the exit code for it."""
    # fsencode gives back the bytes of arguments that are not valid text.
    line = os.fsencode(f"error: {escape_line_breaks(message)}\n")
    sys.stdout.buffer.write(line)
    return USAGE_EXIT_CODE


def escape_line_breaks(text):
    """Write each line break as an escape such as \\n."""
    return "".join(
        repr(char)[1:-1] if char.splitlines() == [""] else char
        for char in text
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
