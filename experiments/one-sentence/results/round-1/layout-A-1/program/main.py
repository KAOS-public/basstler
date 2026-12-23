"""Command line entry point.

python3 main.py render [--width N] [--page N]
python3 main.py outline [--width N]
"""

import os
import sys

from directives import TextError
from fill import render
from options import ArgumentError, parse_options, parse_page, parse_width
from outline import outline

# Each command with the options it takes.
COMMANDS = {
    "render": (render, {"--width": parse_width, "--page": parse_page}),
    "outline": (outline, {"--width": parse_width}),
}
TEXT_EXIT_CODE = 1
USAGE_EXIT_CODE = 2


def report_error(line, exit_code):
    """Print the error line and return the exit code."""
    # A line break in an argument must not break the report into two lines.
    line = line.replace("\r", "\\r").replace("\n", "\\n")
    # fsencode gives back the bytes of input that is not valid text.
    sys.stdout.buffer.write(os.fsencode(f"{line}\n"))
    return exit_code


def report_usage_error(message):
    return report_error(f"error: {message}", USAGE_EXIT_CODE)


def main(arguments):
    """Run the command named by the first argument and return the exit code."""
    if not arguments or arguments[0] not in COMMANDS:
        return report_usage_error("usage")
    command, known_options = COMMANDS[arguments[0]]
    try:
        options = parse_options(arguments[1:], known_options)
    except ArgumentError as error:
        return report_usage_error(str(error))
    try:
        output = command(sys.stdin.read(), **options)
    except TextError as error:
        return report_error(str(error), TEXT_EXIT_CODE)
    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
