"""Command line entry point.

python3 main.py render [--width N] [--page N]
python3 main.py outline [--width N]
"""

import sys

from errors import TextError
from options import ArgumentError, number_between, read_options
from outline import outline
from render import render

# Each command with the readers of its options. The option --name is handed
# to the command as the keyword argument name.
WIDTH_OPTION = {"--width": number_between(20, 200)}
COMMANDS = {
    "render": (render, {**WIDTH_OPTION, "--page": number_between(10, 200)}),
    "outline": (outline, WIDTH_OPTION),
}
TEXT_EXIT_CODE = 1
USAGE_EXIT_CODE = 2


def main(arguments):
    """Run the command named by the first argument and return the exit code."""
    if not arguments or arguments[0] not in COMMANDS:
        return refuse("error: usage", USAGE_EXIT_CODE)
    command, readers = COMMANDS[arguments[0]]
    try:
        options = read_options(arguments[1:], readers)
    except ArgumentError as error:
        return refuse(str(error), USAGE_EXIT_CODE)
    keywords = {name.removeprefix("--"): value
                for name, value in options.items()}
    try:
        output = command(sys.stdin.read(), **keywords)
    except TextError as error:
        return refuse(str(error), TEXT_EXIT_CODE)
    sys.stdout.write(output)
    return 0


def refuse(message, exit_code):
    """Print why the command is refused and return the exit code for that."""
    # Input that is not valid text is printed with its original bytes.
    sys.stdout.reconfigure(errors="surrogateescape")
    print(message)
    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
