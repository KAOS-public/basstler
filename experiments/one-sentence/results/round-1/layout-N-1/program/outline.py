"""Print an overview of the headings of a text."""
from contents import indented_title
from fill import shorten
from parts import end_lines
from render import DEFAULT_WIDTH, read_text
from settings import Settings


def outline(text, width=DEFAULT_WIDTH):
    """Return one line for each heading, ended by a newline.

    Raise TextError for the errors that render has at the same width.
    """
    # One reading finds all headings and every error of the text.
    _, headings = read_text(text, Settings(width))
    return end_lines([outline_line(heading, width) for heading in headings])


def outline_line(heading, width):
    """Return the line number and the title, shortened to the width."""
    return shorten(f"{heading.line_number}: {indented_title(heading)}", width)
