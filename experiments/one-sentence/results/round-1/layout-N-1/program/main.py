"""Command line entry: python3 main.py <command> [<option> <value>]..."""
import sys

from errors import TextError
from options import ArgumentError, number, parse_options
from outline import outline
from render import render

WIDTH_OPTION = {"--width": number(20, 200)}
# Each command with the options it knows.
COMMANDS = {
    "render": (render, {**WIDTH_OPTION, "--page": number(10, 200)}),
    "outline": (outline, WIDTH_OPTION),
}
USAGE_EXIT_CODE = 2
TEXT_ERROR_EXIT_CODE = 1


def main(arguments):
    """Run the command named by the first argument and return the exit code."""
    # An error line repeats an argument, which may not be valid text.
    sys.stdout.reconfigure(errors="surrogateescape")
    if not arguments or arguments[0] not in COMMANDS:
        print("error: usage")
        return USAGE_EXIT_CODE
    command, known_options = COMMANDS[arguments[0]]
    try:
        options = parse_options(arguments[1:], known_options)
    except ArgumentError as error:
        print(error)
        return USAGE_EXIT_CODE
    try:
        output = command(sys.stdin.read(), **options)
    except TextError as error:
        print(error)
        return TEXT_ERROR_EXIT_CODE
    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
