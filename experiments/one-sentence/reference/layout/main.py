"""The command line of the layout engine."""

from __future__ import annotations

import re
import sys

from reader import Reader, TextError
from text import STEP, center, shorten

LIMITS = {"--width": (20, 200), "--page": (10, 200)}
COMMANDS = {"render": ["--width", "--page"], "outline": ["--width"]}
INTRODUCED = {"render": 1, "outline": 20, "--width": 2, "--page": 19}


class UsageError(Exception):
    """A wrong command line."""


def read_options(arguments: list[str]) -> dict[str, int]:
    """Check the arguments from left to right and return the option values."""
    if not arguments or INTRODUCED.get(arguments[0], 99) > STEP or arguments[0] not in COMMANDS:
        raise UsageError("usage")
    options: dict[str, int] = {}
    for index in range(1, len(arguments), 2):
        option = arguments[index]
        if option not in COMMANDS[arguments[0]] or INTRODUCED[option] > STEP:
            raise UsageError(f"unknown option: {option}")
        if option in options:
            raise UsageError(f"option given twice: {option}")
        if index + 1 == len(arguments):
            raise UsageError(f"missing value: {option}")
        value = arguments[index + 1]
        low, high = LIMITS[option]
        if not re.fullmatch(r"[1-9][0-9]{0,3}", value) or not low <= int(value) <= high:
            raise UsageError(f"bad value: {option}: {value}")
        options[option] = int(value)
    return options


def paginate(lines: list[str], length: int, width: int) -> list[str]:
    """Cut the output into numbered pages."""
    result: list[str] = []
    position = page = 0
    while True:
        while position < len(lines) and not lines[position]:
            position += 1
        if position == len(lines):
            return result
        page += 1
        taken = lines[position: position + length - 2]
        position += len(taken)
        result += taken + [""] * (length - 1 - len(taken))
        result.append(center(f"- {page} -", width))


def run(arguments: list[str]) -> list[str]:
    """Return the lines a call prints."""
    options = read_options(arguments)
    width = options.get("--width", 60)
    reader = Reader(width)
    reader.read(sys.stdin.read())
    if arguments[0] == "outline":
        return [
            shorten(f"{heading.line_number}: {'  ' * (heading.level - 1)}{heading.title}", width)
            for heading in reader.headings
        ]
    lines = reader.output()
    return paginate(lines, options["--page"], width) if "--page" in options else lines


def main() -> int:
    """Run the program and return its exit code."""
    try:
        lines = run(sys.argv[1:])
    except UsageError as error:
        print(f"error: {error}".rstrip(" "))
        return 2
    except TextError as error:
        print(error)
        return 1
    if lines:
        print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
