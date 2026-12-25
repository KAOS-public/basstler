"""Turn a marked-up text into plain text of a chosen width."""

import re
from itertools import groupby
from typing import NamedTuple

from blocks import Layout, OpenBlocks, check_room, join_parts
from directives import (
    is_directive,
    read_table_line,
    read_verbatim_line,
    run_directive,
)
from filling import fill, fill_after
from names import put_values
from notes import Notes
from pages import paginate
from shortening import shorten
from toc import Heading

DEFAULT_WIDTH = 60
HEADING_MARKERS = ("#", "##", "###")
# The character of the line below a title, for the levels that have one.
UNDERLINES = {1: "=", 2: "-"}
# The first line of a list item; the groups are the indentation of its level
# and the sign, which is "+" for a numbered item.
ITEM = re.compile(r"((?:  ){0,2})([-+])\s+(?=\S)")


class Line(NamedTuple):
    """A line of the text and its number, counted from 1."""

    number: int
    text: str


def render(text, width=DEFAULT_WIDTH, page=None):
    """Return the printed form of the whole text or raise TextError.

    With page, the output is cut into pages of that many lines.
    """
    _headings, parts = lay_out_whole(text, width)
    if page is None:
        return join_blocks(parts)
    return as_text(paginate(join_parts(parts), page, width))


def lay_out_whole(text, width):
    """Return the headings and the printed parts of the whole text.

    TextError is raised for any wrong line, so every command that reads a text
    this way refuses the same texts.
    """
    # A table of contents also lists the headings after it, so the text is
    # laid out once to find them all and then again to print them.
    headings = lay_out(text, width, []).headings
    blocks = lay_out(text, width, headings)
    parts = blocks.finish()
    return headings, [*parts, blocks.notes.printed(width)]


def lay_out(text, width, contents):
    """Read all lines of the text and return the blocks they make.

    The contents are the headings that a table of contents lists.
    """
    blocks = OpenBlocks(Layout(width), contents, Notes())
    # The lines of text since the last directive.
    pending = []
    for number, written in enumerate(text.split("\n"), start=1):
        if blocks.verbatim:
            read_verbatim_line(number, written, blocks)
            continue
        line = put_values(number, written, blocks.layout.values)
        if blocks.in_table:
            read_table_line(number, line, blocks)
        elif is_directive(line):
            add_text(pending, blocks)
            pending = []
            run_directive(number, line, blocks)
        else:
            pending.append(Line(number, line))
    add_text(pending, blocks)
    return blocks


def join_blocks(blocks):
    """Join the blocks that have lines, with one empty line between them."""
    return as_text(join_parts(blocks))


def as_text(lines):
    """Return the lines as one text, each of them ended."""
    return "".join(line + "\n" for line in lines)


def add_text(lines, blocks):
    """Add lines without directives to the innermost open block."""
    for level, group in groupby(
        lines, key=lambda line: heading_level(line.text)
    ):
        if level:
            for line in group:
                add_heading(level, line, blocks)
        else:
            for run in runs_of_text(group):
                numbered = number_references(run, blocks.notes)
                for part in paragraph_and_list(numbered, blocks.layout):
                    blocks.add(part)


def number_references(lines, notes):
    """Return the lines with note numbers in place of the references."""
    return [Line(number, notes.put_numbers(number, text))
            for number, text in lines]


def add_heading(level, line, blocks):
    """Print the heading on the line and note it for the lists of headings."""
    title = " ".join(line.text.split()[1:])
    if blocks.layout.number_headings:
        title = f"{blocks.heading_counts.next_number(level)} {title}"
    blocks.headings.append(Heading(level, title, line.number))
    blocks.add(printed_heading(level, title, blocks.layout.width))


def heading_level(line):
    """Return 1, 2 or 3 for a heading and 0 for any other line."""
    if not line.startswith("#"):
        return 0
    marker, *title = line.split()
    return len(marker) if title and marker in HEADING_MARKERS else 0


def printed_heading(level, title, width):
    """Return the title, underlined if its level has a line below."""
    title = shorten(title, width)
    if level not in UNDERLINES:
        return [title]
    return [title, UNDERLINES[level] * len(title)]


def runs_of_text(lines):
    """Yield each run of neighbouring lines that are not blank."""
    for has_words, group in groupby(lines, lambda line: bool(line.text.split())):
        if has_words:
            yield list(group)


def paragraph_and_list(lines, layout):
    """Yield the paragraph above the first item, then the list from there on.

    Either of the two has no printed lines if the run has no such part.
    """
    paragraph, *items = split_before_items(lines)
    width = layout.width
    yield layout.align(fill(words_of(paragraph), width), width)
    yield numbered_list(items, width)


def split_before_items(lines):
    """Cut the lines before each item line; the first piece may be empty."""
    pieces = [[]]
    for line in lines:
        if ITEM.match(line.text):
            pieces.append([])
        pieces[-1].append(line)
    return pieces


def numbered_list(items, width):
    """Return the lines of one list; numbering starts anew in each list."""
    numbering = Numbering()
    printed = []
    for item in items:
        marker = numbering.marker_of(ITEM.match(item[0].text))
        check_room(item[0].number, width - len(marker))
        printed.extend(list_item(marker, item, width))
    return printed


class Numbering:
    """Count the numbered items of one list, level by level."""

    def __init__(self):
        # Maps the indentation of a level to its last number.
        self._last_numbers = {}

    def marker_of(self, item):
        """Return what is printed before the first word of the next item."""
        # The printed indentation of a level is the same as the written one.
        indent, sign = item.groups()
        self._forget_levels_below(len(indent))
        if sign == "-":
            return indent + "- "
        number = self._last_numbers.get(len(indent), 0) + 1
        self._last_numbers[len(indent)] = number
        return f"{indent}{number}. "

    def _forget_levels_below(self, indentation):
        """Let the levels with more indentation start again at 1."""
        for deeper in [n for n in self._last_numbers if n > indentation]:
            del self._last_numbers[deeper]


def list_item(marker, lines, width):
    """Return the item with its further lines under its first word."""
    _sign, *words = words_of(lines)
    return fill_after(marker, words, width)


def words_of(lines):
    """Return the words of all the lines, in order."""
    return [word for line in lines for word in line.text.split()]
