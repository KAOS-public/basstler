"""Turning a marked-up text into plain text of a limited width."""

from functools import partial
from itertools import groupby
from operator import itemgetter

from blocks import (
    ItemList,
    Paragraph,
    SourceLine,
    read_heading,
    read_item,
    read_verbatim,
    stack_parts,
)
from directives import is_directive, read_directive
from errors import TextError
from names import UnknownValue
from nesting import Nesting, nest_blocks
from pages import paginate
from table import read_rows

DEFAULT_WIDTH = 60
BLANKS = " \t"
# The directives whose blocks are closed only by a lone `.end`, each with the
# kind of the lines inside.
KINDS_INSIDE = {".verbatim": "verbatim", ".table": "row"}
# What reads all the lines inside such a block into its one part.
READERS_INSIDE = {"verbatim": read_verbatim, "row": read_rows}


def is_blank(line):
    return not line.strip(BLANKS)


def kind_of(line, number):
    if is_blank(line):
        return "blank"
    if is_directive(line):
        return "directive"
    return "heading" if read_heading(line, number) else "text"


def is_alone(directive, line):
    """Tell whether `line` is the directive with nothing but blanks after it."""
    return line.rstrip(BLANKS) == directive


def sort_lines(lines, put_in_values):
    """Yield each line with its kind and its number.

    Each line is read with the values put in by `put_in_values`. The lines
    inside a verbatim block or table are all of the kind "verbatim" or "row",
    whatever they look like, and only a lone `.end` closes the block. Those of
    a verbatim block stay as written.

    A name without a value ends the reading: its line is of the kind "error",
    with the TextError in place of the line.
    """
    inside = None
    for number, line in enumerate(lines, start=1):
        if inside == "verbatim" and not is_alone(".end", line):
            yield inside, number, line
            continue
        try:
            line = put_in_values(line)
        except UnknownValue as error:
            # Not raised here: lines are read ahead of the blocks before them,
            # and the errors of those come first.
            yield "error", number, TextError(number, f"unknown value: {error}")
            return
        if inside and not is_alone(".end", line):
            yield inside, number, line
        else:
            inside = KINDS_INSIDE.get(line.rstrip(BLANKS))
            yield kind_of(line, number), number, line


def read_text_run(numbered_lines):
    """Yield the paragraph and the list in neighbouring lines of ordinary text.

    Either may be missing. The list starts at the first line that starts an
    item; each later line starts the next item or belongs to the one before it.
    Each comes with the number of its first line.
    """
    paragraph_lines = []
    items = []
    for number, line in numbered_lines:
        item = read_item(line, number)
        if item:
            items.append(item)
        elif items:
            items[-1].lines.append(SourceLine(number, line.split()))
        else:
            paragraph_lines.append(SourceLine(number, line.split()))
    if paragraph_lines:
        paragraph = Paragraph(paragraph_lines)
        yield paragraph.line_number, paragraph
    if items:
        yield items[0].line_number, ItemList(items)


def split_blocks(text, put_in_values):
    """Yield the blocks of `text` in their order, reading from top to bottom.

    Each comes with the number of its first line. Paragraphs and lists come
    from runs of neighbouring lines of ordinary text, so any other kind of line
    ends them. The lines inside a verbatim block or table are one block. A
    wrong directive or an unknown value raises a TextError when it is reached.

    The values for a line are asked from `put_in_values` when it is reached. All
    directives before it must have taken effect by then, so the blocks have to
    be yielded and taken one at a time, never collected ahead.
    """
    sorted_lines = sort_lines(text.splitlines(), put_in_values)
    for kind, group in groupby(sorted_lines, key=itemgetter(0)):
        numbered_lines = ((number, line) for _, number, line in group)
        if kind == "error":
            _, error = next(numbered_lines)
            raise error
        elif kind == "heading":
            yield from (
                (number, read_heading(line, number))
                for number, line in numbered_lines
            )
        elif kind == "directive":
            yield from (
                (number, read_directive(line, number))
                for number, line in numbered_lines
            )
        elif kind == "text":
            yield from read_text_run(numbered_lines)
        elif kind in READERS_INSIDE:
            numbers, lines = zip(*numbered_lines)
            yield numbers[0], READERS_INSIDE[kind](lines)


def join_parts(parts, cut=None):
    """Join the printed lines of the parts into the text of the output.

    `cut`, if given, rearranges all lines before they are joined.
    """
    lines = stack_parts(parts)
    if cut:
        lines = cut(lines)
    return "".join(line + "\n" for line in lines)


def read_text(text, width):
    """Read `text` for an output of `width` characters.

    Return the Nesting, which knows what belongs to the whole text, and the
    parts of the text. Every error in the text is raised here, as a TextError.
    """
    nesting = Nesting(width)
    blocks = split_blocks(text, nesting.put_in_values)
    return nesting, nest_blocks(blocks, nesting)


def render(text, width=DEFAULT_WIDTH, page=None):
    """Return the printed form of `text`: empty, or ending in a line end.

    With `page`, it is cut into pages of that many lines.
    """
    nesting, parts = read_text(text, width)
    # The notes come after all other output.
    cut = partial(paginate, length=page, width=width) if page else None
    return join_parts(
        (part.printed(width) for part in [*parts, nesting.notes]), cut
    )
