"""Command line entry point: python3 main.py <command> [--option value]..."""

import re
import sys
from functools import partial

import directives
import layout
import options
import pages


def run_render(width=layout.WIDTH, page=None):
    def printed(text):
        lines = layout.render(text, width)
        return pages.paginate(lines, page, width) if page else lines

    return print_lines(printed)


def run_outline(width=layout.WIDTH):
    return print_lines(partial(layout.render_outline, width=width))


def print_lines(lines_of):
    """Print the lines made from the input text, or what is wrong with it."""
    try:
        lines = lines_of(sys.stdin.read())
    except directives.TextError as error:
        print(one_line(str(error)))
        return 1
    for line in lines:
        print(line)
    return 0


WIDTH_OPTION = {"--width": options.number(20, 200)}
# Each command with the options it takes and the readers of their values.
COMMANDS = {
    "render": (run_render, {**WIDTH_OPTION,
                            "--page": options.number(10, 200)}),
    "outline": (run_outline, WIDTH_OPTION),
}


def one_line(message):
    """Escape what would break the line or cannot be printed."""
    return re.sub(
        "[\n\r\v\f\x1c-\x1e\x85\u2028\u2029\ud800-\udfff]",
        lambda match: repr(match[0])[1:-1],
        message,
    )


def fail(message):
    print(one_line(f"error: {message}"))
    return 2


def main(arguments):
    if not arguments or arguments[0] not in COMMANDS:
        return fail("usage")
    run, readers = COMMANDS[arguments[0]]
    try:
        values = options.parse(arguments[1:], readers)
    except options.OptionError as error:
        return fail(str(error))
    return run(**values)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
