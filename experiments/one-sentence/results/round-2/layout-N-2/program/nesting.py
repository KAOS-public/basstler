"""Putting what is read into the blocks around it.

This keeps the open blocks, with the room and the settings inside each, and
reports what is wrong with the nesting.
"""

from dataclasses import dataclass, field, replace
from operator import attrgetter

from align import align_left
from blocks import (
    AlignmentChange,
    Block,
    BlockEnd,
    Columns,
    Contents,
    Heading,
    ItemList,
    NextColumn,
    NoteDefinition,
    NumberingChange,
    Paragraph,
    ValueChange,
)
from errors import TextError
from names import put_in_values
from notes import Notes
from numbering import HeadingCounts

# The least characters that a block or list item may leave for its text.
MIN_ROOM = 8


def check_room(room, number):
    if room < MIN_ROOM:
        raise TextError(number, "too narrow")


@dataclass
class Level:
    """The text itself or an open block: its parts and what holds inside."""

    parts: list
    width: int
    align: object = align_left
    # The block and its first line; None for the text itself.
    block: Block = None
    number: int = None
    # By the key of the name. Replaced, never changed: blocks share it.
    values: dict = field(default_factory=dict)
    # Whether headings are numbered.
    numbering: bool = False


class Nesting:
    def __init__(self, width):
        self.levels = [Level([], width)]
        # All headings read so far, whatever block they are in.
        self.headings = []
        # Never set back, whatever block the headings are in.
        self.heading_counts = HeadingCounts()
        # The notes of the whole text and the references to them.
        self.notes = Notes()

    @property
    def inner(self):
        return self.levels[-1]

    def put_in_values(self, line):
        """Return `line` with the values that hold where reading has got to."""
        return put_in_values(line, self.inner.values)

    def set_value(self, change):
        self.inner.values = {**self.inner.values, change.key: change.value}

    def open_block(self, block, number):
        self.inner.parts.append(block)
        width = block.inner_width(self.inner.width)
        check_room(width, number)
        # The copy keeps the settings; changes to it end with the block.
        self.levels.append(replace(
            self.inner,
            parts=block.parts,
            width=width,
            block=block,
            number=number,
        ))

    def close_block(self, number):
        if len(self.levels) == 1:
            raise TextError(number, "nothing to end")
        ended = self.levels.pop()
        if not ended.block.fits(ended.width):
            raise TextError(ended.number, "too narrow")

    def next_column(self, number):
        block = self.inner.block
        if not isinstance(block, Columns):
            raise TextError(number, "no columns here")
        if block.is_at_last_column():
            raise TextError(number, "too many columns")
        # Only the parts change, so the settings carry on.
        self.inner.parts = block.start_column()

    def add_heading(self, heading):
        """Number the heading if asked for, and list it for `.toc`."""
        if self.inner.numbering:
            number = self.heading_counts.next_number(heading.level)
            heading.title = f"{number} {heading.title}"
        self.headings.append(heading)

    def add_part(self, part):
        if isinstance(part, Paragraph):
            part.align = self.inner.align
            self.notes.number_references(part.lines)
        if isinstance(part, Heading):
            self.add_heading(part)
        if isinstance(part, Contents):
            part.headings = self.headings
        if isinstance(part, ItemList):
            for item in part.items:
                check_room(item.text_room(self.inner.width), item.line_number)
                self.notes.number_references(item.lines)
        self.inner.parts.append(part)

    def add(self, number, read):
        """Take in what was read, starting at the `number`th line."""
        if isinstance(read, Block):
            self.open_block(read, number)
        elif isinstance(read, BlockEnd):
            self.close_block(number)
        elif isinstance(read, NextColumn):
            self.next_column(number)
        elif isinstance(read, AlignmentChange):
            self.inner.align = read.align
        elif isinstance(read, NumberingChange):
            self.inner.numbering = read.on
        elif isinstance(read, ValueChange):
            self.set_value(read)
        elif isinstance(read, NoteDefinition):
            self.notes.define(read, number)
        else:
            self.add_part(read)

    def open_block_errors(self):
        """Return the error about the outermost block left open, if any."""
        return [
            TextError(level.number, f"not closed: {level.block.directive}")
            for level in self.levels[1:2]
        ]

    def finish(self):
        """Return the parts of the text.

        No block may be left open and no reference be without a note; of these
        errors the one with the smallest line number is raised.
        """
        errors = self.open_block_errors() + self.notes.unknown_errors()
        if errors:
            raise min(errors, key=attrgetter("number"))
        return self.inner.parts


def nest_blocks(numbered_blocks, nesting):
    """Put the blocks into `nesting`; return the parts, each block with its own.
    """
    for number, read in numbered_blocks:
        nesting.add(number, read)
    return nesting.finish()
