"""Splits a text into its headings, directives, paragraphs and lists."""

from dataclasses import replace
from typing import NamedTuple

from bullets import Numbering, read_item, text_room
from directives import (
    Block,
    Columns,
    End,
    HeadingNumbering,
    NextColumn,
    Note,
    Set,
    Table,
    Toc,
    Verbatim,
    read_directive,
)
from errors import TextError
from headings import Heading, HeadingNumbers, read_heading
from names import Values
from notes import NoteList, Notes
from paragraphs import has_any_word, split_paragraphs
from tables import column_widths, read_table_rows
from verbatim import read_verbatim_lines

# The fewest characters that a block or list item may leave for its text.
LEAST_ROOM = 8


class Level(NamedTuple):
    """The text itself, or a block in it that is still open."""

    blocks: list  # What has been read into it so far.
    width: int  # The room for its content.
    block: Block = None  # The block that is open; None for the text itself.
    line_number: int = 0  # The line of that directive.


class Document(NamedTuple):
    """What has been read from a whole text."""

    blocks: list  # As split_blocks() returns them.
    # Every heading with the number of its line, as (number, Heading), in order.
    headings: list


def split_blocks(text, width):
    """Return the blocks of the text, in order.

    A block is a Heading, the block of a directive, a BulletList or the list of
    the words of a paragraph. A Block holds the blocks up to its .end, among
    them a NextColumn for each .next of Columns. A Verbatim holds the lines up
    to its .end and a Table the rows up to its .end. A Toc holds the headings
    of the whole text. The title of a Heading starts with its number if a
    .numbering on holds for it. If notes are referred to, the last block is a
    NoteList of them. The width is the room for the whole text. The values of
    names are put into every line that is not verbatim text before it is read,
    and then the references to notes in paragraphs and lists are numbered; a
    name without a value makes its line wrong before all else. The
    first wrong line raises a TextError; a reference without a note does so
    only if no line is wrong otherwise.
    """
    return read_document(text, width).blocks


def read_document(text, width):
    """Return the Document of the text, read into a room of the width.

    A wrong line raises a TextError, as told for split_blocks().
    """
    levels = [Level([], width)]  # The innermost open block is the last one.
    ordinary_lines = []  # Those not yet split into paragraphs and lists.
    numbering = Numbering()  # That of the list the current line may be in.
    values = Values()
    notes = Notes()
    heading_numbers = HeadingNumbers()
    headings = []  # All those read so far; every Toc shares this list.
    heading_line_numbers = []  # The line of each of them.
    # Lines are read one by one from the top, so the first error stops it all.
    numbered_lines = enumerate(text.splitlines(), start=1)
    for number, written in numbered_lines:
        line = values.put_in(written, number)
        read = read_line(line, number)
        if isinstance(read, str):
            if not has_any_word(read):
                numbering.restart()
            check_item(read, numbering, levels[-1].width, number)
            ordinary_lines.append(notes.number_references(read, number))
        else:
            numbering.restart()
            end_text(ordinary_lines, levels[-1])
            # Lines taken here are not read by this loop.
            take_lines(read, numbered_lines, number, levels[-1].width, values)
            if isinstance(read, Set):
                values.set(read.name, read.value)
            elif isinstance(read, Note):
                notes.define(read.label, read.text, number)
            elif isinstance(read, HeadingNumbering):
                heading_numbers.on = read.on
            else:
                if isinstance(read, Heading):
                    heading_line_numbers.append(number)
                block = with_headings(read, headings, heading_numbers)
                add_block(block, number, levels)
    end_text(ordinary_lines, levels[-1])
    check_all_closed(levels)
    blocks = with_notes(levels[0].blocks, notes.referred())
    return Document(blocks, list(zip(heading_line_numbers, headings)))


def with_notes(blocks, texts):
    """Return the blocks followed by a NoteList, if there are any texts."""
    return [*blocks, NoteList(texts)] if texts else blocks


def read_line(line, line_number):
    """Return the block that the line is by itself, or else the line."""
    return read_heading(line) or read_directive(line, line_number) or line


def with_headings(block, headings, heading_numbers):
    """Number a Heading and add it to the headings, or give a Toc all of them.

    The list itself is handed to the Toc, so headings added later are in it
    too. Any other block is left as it is.
    """
    if isinstance(block, Heading):
        block = heading_numbers.number(block)
        headings.append(block)
    if isinstance(block, Toc):
        return replace(block, headings=headings)
    return block


def take_lines(block, numbered_lines, number, width, values):
    """Give a Verbatim or Table that starts in a room of the width its lines.

    Any other block is left as it is.
    """
    if isinstance(block, Verbatim):
        block.lines.extend(read_verbatim_lines(numbered_lines, number))
    if isinstance(block, Table):
        rows = read_table_rows(numbered_lines, number, values.put_in)
        # Checked now, so that no error further down is reported first.
        if column_widths(rows, width) is None:
            raise TextError(number, "too narrow")
        block.rows.extend(rows)


def check_item(line, numbering, width, line_number):
    """Refuse a line that starts a list item with too little room."""
    item = read_item(line)
    if item:
        check_room(text_room(numbering.number(item), width), line_number)


def check_room(room, line_number):
    if room < LEAST_ROOM:
        raise TextError(line_number, "too narrow")


def end_text(ordinary_lines, level):
    """Move the paragraphs and lists of the lines into the level."""
    level.blocks.extend(split_paragraphs("\n".join(ordinary_lines)))
    ordinary_lines.clear()


def add_block(block, line_number, levels):
    """Add the block of a heading or directive, opening or closing a level."""
    if isinstance(block, End):
        close_level(levels, line_number)
        return
    if isinstance(block, NextColumn):
        check_next_column(levels[-1], line_number)
    levels[-1].blocks.append(block)
    if isinstance(block, Block):
        levels.append(open_level(block, levels[-1].width, line_number))


def open_level(block, width, line_number):
    """Return the level of a block that starts in a room of the width."""
    room = block.content_width(width)
    check_room(room, line_number)
    return Level(block.blocks, room, block, line_number)


def check_next_column(level, line_number):
    """Refuse a .next where there is no further column to go to."""
    if not isinstance(level.block, Columns):
        raise TextError(line_number, "no columns here")
    if level.blocks.count(NextColumn()) == level.block.count - 1:
        raise TextError(line_number, "too many columns")


def close_level(levels, line_number):
    if len(levels) == 1:
        raise TextError(line_number, "nothing to end")
    levels.pop()


def check_all_closed(levels):
    """Refuse a text that ends inside a block, naming the innermost one."""
    if len(levels) > 1:
        innermost = levels[-1]
        problem = f"not closed: {innermost.block.name}"
        raise TextError(innermost.line_number, problem)
