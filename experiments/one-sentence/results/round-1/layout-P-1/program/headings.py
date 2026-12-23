"""Reads and prints headings."""

from typing import NamedTuple

from shorten import shorten

# The line drawn below the title of each level; None draws no line.
UNDERLINES = {1: "=", 2: "-", 3: None}


class Heading(NamedTuple):
    level: int
    title: str


def read_heading(line):
    """Return the heading that the line is, or None if it is ordinary text."""
    if not line.startswith("#"):
        return None
    marker, *words = line.split()
    level = len(marker)
    if marker != "#" * level or level not in UNDERLINES or not words:
        return None
    return Heading(level, " ".join(words))


class HeadingNumbers:
    """Numbers the headings of one text, from the top."""

    def __init__(self):
        self.on = False  # Whether the next headings carry numbers.
        self.counts = [0] * max(UNDERLINES)  # From level 1 downwards.

    def number(self, heading):
        """Return the next heading with its number in its title, if it is on.

        A heading without a number changes no count.
        """
        if not self.on:
            return heading
        level = heading.level
        self.counts[level - 1] += 1
        self.counts[level:] = [0] * (len(self.counts) - level)
        number = ".".join(map(str, self.counts[:level]))
        return heading._replace(title=f"{number} {heading.title}")


def heading_lines(heading, width):
    """Return the printed lines of the heading."""
    title = shorten(heading.title, width)
    underline = UNDERLINES[heading.level]
    if underline is None:
        return [title]
    return [title, underline * len(title)]
