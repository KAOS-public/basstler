"""Turns a marked-up text into plain text of a fixed width."""

from align import ALIGNERS
from blocks import split_blocks
from boxes import box_lines
from bullets import BulletList, list_lines
from columns import column_lines, split_columns
from directives import (
    Align,
    Box,
    Columns,
    NextColumn,
    Quote,
    Rule,
    Table,
    Toc,
    Verbatim,
    rule_lines,
)
from fill import fill
from headings import Heading, heading_lines
from notes import NoteList, note_lines
from pages import paged_lines
from quotes import quote_lines
from tables import table_lines
from toc import toc_lines

DEFAULT_WIDTH = 60
DEFAULT_ALIGNMENT = "left"


def render(text, width=DEFAULT_WIDTH, page=None):
    """Return the printed form of the text, each line ended by a newline.

    With a page length the lines are cut into pages of that many lines. A wrong
    line of the text raises a TextError.
    """
    blocks = split_blocks(text, width)
    parts = printed_blocks(blocks, width, DEFAULT_ALIGNMENT)
    lines = joined_lines(parts)
    if page is not None:
        lines = paged_lines(lines, page, width)
    return as_text(lines)


def printed_blocks(blocks, width, alignment):
    """Yield the printed lines of every block that is not an Align.

    A NextColumn has no lines and gives None, to mark its place.
    The alignment is the one in force before the first block. An Align changes
    it for the blocks after it, but not for those around this list of blocks.
    """
    for block in blocks:
        if isinstance(block, Align):
            alignment = block.alignment
        else:
            yield block_lines(block, width, alignment)


def joined_lines(parts):
    """Return the lines of the parts with an empty line between two parts.

    A part without lines is left out, so that it leaves no empty line.
    """
    lines = []
    for part in filter(None, parts):
        if lines:
            lines.append("")
        lines.extend(part)
    return lines


def block_lines(block, width, alignment):
    """Return the printed lines of a block, or None for a NextColumn.

    The alignment applies only to paragraphs, also to those inside other
    blocks.
    """
    return PRINTERS[type(block)](block, width, alignment)


def content_lines(block, width, alignment):
    """Return the printed lines of the content of a Box or Quote.

    The width is the room for the whole block. An Align in the content holds
    only up to its end.
    """
    inner_width = block.content_width(width)
    return joined_lines(printed_blocks(block.blocks, inner_width, alignment))


def box_block_lines(block, width, alignment):
    """Return the printed lines of the box in a room of the width."""
    content = content_lines(block, width, alignment)
    return box_lines(block.title, content, width)


def quote_block_lines(block, width, alignment):
    """Return the printed lines of the quote in a room of the width."""
    content = content_lines(block, width, alignment)
    return quote_lines(block.author, content, width)


def columns_block_lines(block, width, alignment):
    """Return the printed lines of the columns in a room of the width."""
    column_width = block.content_width(width)
    # The columns are printed in one go, so an Align holds in the next one.
    parts = printed_blocks(block.blocks, column_width, alignment)
    columns = [joined_lines(column) for column in split_columns(parts)]
    return column_lines(columns, column_width)


def paragraph_lines(words, width, alignment):
    """Return the printed lines of the paragraph that has these words."""
    return ALIGNERS[alignment](fill(words, width), width)


# For each type of block, what returns its lines from the block, the width of
# its room and the alignment. A paragraph is the list of its words.
PRINTERS = {
    list: paragraph_lines,
    Box: box_block_lines,
    Quote: quote_block_lines,
    Columns: columns_block_lines,
    NextColumn: lambda block, width, alignment: None,
    Heading: lambda block, width, alignment: heading_lines(block, width),
    Rule: lambda block, width, alignment: rule_lines(width),
    BulletList: lambda block, width, alignment: list_lines(block, width),
    Verbatim: lambda block, width, alignment: block.lines,
    Table: lambda block, width, alignment: table_lines(block.rows, width),
    Toc: lambda block, width, alignment: toc_lines(block, width),
    NoteList: lambda block, width, alignment: note_lines(block.texts, width),
}


def as_text(lines):
    return "".join(line + "\n" for line in lines)
