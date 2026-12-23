"""Turn input text into blocks of output laid out to a fixed width."""

import re
from dataclasses import dataclass, field, replace

from align import ALIGNMENTS
from boxes import Box
from columns import Columns
from directives import (
    Align,
    DefineNote,
    End,
    NextColumn,
    Numbering,
    SetValue,
    TextError,
    is_directive,
    parse_directive,
)
from layout import (
    BLANKS,
    fill_words,
    hanging_lines,
    indent,
    set_apart,
    shorten,
)
from notes import Notes
from numbering import HeadingCounts
from pages import paginate
from quote import Quote
from table import Table
from toc import Toc
from values import UnknownValue, Values
from verbatim import Verbatim, is_end_line, written_form

WIDTH = 60
HEADING = re.compile(rf"(#{{1,3}})[{BLANKS}]+(.*)")
# Two spaces of indentation for each level below the first; "+" numbers it.
ITEM = re.compile(rf"((?:  ){{0,2}})([-+])[{BLANKS}]+(.*)")
NUMBERED_SIGN = "+"
BULLET = "- "
# The character of the line below a title, by level; other levels have none.
UNDERLINES = {1: "=", 2: "-"}
# The fewest characters that a block or a list item may leave for its text.
MIN_TEXT_WIDTH = 8


@dataclass
class Paragraph:
    words: list[str]
    alignment: str

    def lines(self, width):
        align = ALIGNMENTS[self.alignment]
        return align(fill_words(self.words, width), width)


@dataclass
class Heading:
    level: int
    words: list[str]
    # The line of the input that the heading stands on.
    line_number: int = 0

    @property
    def title(self):
        return " ".join(self.words)

    def lines(self, width):
        title = shorten(self.title, width)
        if self.level not in UNDERLINES:
            return [title]
        return [title, UNDERLINES[self.level] * len(title)]


@dataclass
class Item:
    level: int
    words: list[str]
    numbered: bool = False
    # What is printed before the first word; its list sets that of a number.
    marker: str = BULLET

    def text_width(self, width):
        return width - len(indent(self.level) + self.marker)

    def lines(self, width):
        start = indent(self.level) + self.marker
        return hanging_lines(start, self.words, width)


@dataclass
class ItemList:
    items: list[Item] = field(default_factory=list)
    # By level, the last number that a later item may still count on from.
    last_numbers: dict[int, int] = field(default_factory=dict)

    def append(self, item):
        """Add the item, giving it its number if it is a numbered one."""
        self.forget_numbers_below(item.level)
        if item.numbered:
            number = self.last_numbers.get(item.level, 0) + 1
            self.last_numbers[item.level] = number
            item.marker = f"{number}. "
        self.items.append(item)

    def forget_numbers_below(self, level):
        """Let the levels under the given one start at 1 again."""
        self.last_numbers = {
            other: number
            for other, number in self.last_numbers.items()
            if other <= level
        }

    def lines(self, width):
        return [line for item in self.items for line in item.lines(width)]


def parse_heading(line):
    """Return the heading written on the line, or None if it is not one."""
    match = HEADING.match(line)
    if not match:
        return None
    marks, rest = match.groups()
    words = rest.split()
    return Heading(len(marks), words) if words else None


def parse_item(line):
    """Return the list item that starts on the line, or None if none does."""
    match = ITEM.match(line)
    if not match:
        return None
    indent, sign, rest = match.groups()
    words = rest.split()
    if not words:
        return None
    return Item(len(indent) // 2 + 1, words, sign == NUMBERED_SIGN)


@dataclass
class Settings:
    """What directives set for the text that follows them."""

    alignment: str = "left"
    # Whether headings get numbers.
    numbering: bool = False


@dataclass
class Scope:
    """The text itself or an open block: where what follows goes, and how."""

    content: list
    width: int
    settings: Settings
    # The open block; None for the text itself.
    block: Box | Columns | Quote | Table | Verbatim | None = None
    line_number: int = 0


def check_room(text_width, line_number):
    if text_width < MIN_TEXT_WIDTH:
        raise TextError(line_number, "too narrow")


class BlockBuilder:
    """Collect blocks, keeping track of what the next line may continue."""

    def __init__(self, width):
        # The text itself first, then the open blocks from the outermost on.
        self.scopes = [Scope([], width, Settings())]
        # Unlike the settings, the values last beyond the end of a block.
        self.values = Values()
        # The headings of the whole text, for the tables of contents.
        self.headings = []
        # Like the values, the counts last beyond the end of a block.
        self.heading_counts = HeadingCounts()
        # The notes of the whole text and the references to them.
        self.notes = Notes()
        self.end_open_blocks()

    @property
    def scope(self):
        return self.scopes[-1]

    def end_open_blocks(self):
        """Let no later line continue a paragraph, an item or a list."""
        self.open_words = None
        self.open_list = None

    def add(self, block):
        self.end_open_blocks()
        self.scope.content.append(block)

    def put_values(self, line, line_number):
        """Return the line with the values put in, or raise TextError."""
        try:
            return self.values.put_into(line)
        except UnknownValue as error:
            message = f"unknown value: {error}"
            raise TextError(line_number, message) from None

    def add_heading(self, heading, line_number):
        heading.line_number = line_number
        if self.scope.settings.numbering:
            number = self.heading_counts.next_number(heading.level)
            heading.words.insert(0, number)
        self.headings.append(heading)
        self.add(heading)

    def add_toc(self, toc):
        toc.headings = self.headings
        self.add(toc)

    def add_directive(self, meaning, line_number):
        if isinstance(meaning, Align):
            self.end_open_blocks()
            self.scope.settings.alignment = meaning.alignment
        elif isinstance(meaning, Numbering):
            self.end_open_blocks()
            self.scope.settings.numbering = meaning.on
        elif isinstance(meaning, SetValue):
            self.end_open_blocks()
            self.values.set(meaning.name, meaning.value)
        elif isinstance(meaning, DefineNote):
            self.define_note(meaning, line_number)
        elif isinstance(meaning, (Box, Columns, Quote, Table, Verbatim)):
            self.open_block(meaning, line_number)
        elif isinstance(meaning, End):
            self.close_block(line_number)
        elif isinstance(meaning, NextColumn):
            self.next_column(line_number)
        elif isinstance(meaning, Toc):
            self.add_toc(meaning)
        else:
            self.add(meaning)

    def define_note(self, note, line_number):
        self.end_open_blocks()
        if not self.notes.define(note.label, note.words):
            message = f"note given twice: {note.label}"
            raise TextError(line_number, message)

    def open_block(self, block, line_number):
        """Add the block and let what follows go into its content."""
        width = block.inner_width(self.scope.width)
        check_room(width, line_number)
        self.add(block)
        # A copy, so that changes inside the block end with it.
        settings = replace(self.scope.settings)
        self.scopes.append(
            Scope(block.content, width, settings, block, line_number)
        )

    def close_block(self, line_number):
        if len(self.scopes) == 1:
            raise TextError(line_number, "nothing to end")
        self.end_open_blocks()
        self.scopes.pop()

    def next_column(self, line_number):
        """Let what follows go into the next column of the open block."""
        block = self.scope.block
        if not isinstance(block, Columns):
            raise TextError(line_number, "no columns here")
        if not block.next_column():
            raise TextError(line_number, "too many columns")
        self.end_open_blocks()
        # The settings stay, as they carry on from column to column.
        self.scope.content = block.content

    def in_verbatim(self):
        return isinstance(self.scope.block, Verbatim)

    def add_verbatim_line(self, line, line_number):
        """Keep the line as written, unless it closes the verbatim block."""
        if is_end_line(line):
            self.close_block(line_number)
        else:
            self.scope.content.append(written_form(line))

    def in_table(self):
        return isinstance(self.scope.block, Table)

    def add_table_line(self, line, line_number):
        """Take the line as a row, unless it closes the table."""
        if not is_end_line(line):
            self.scope.block.add_line(line)
        elif self.scope.block.fits(self.scope.width):
            self.close_block(line_number)
        else:
            raise TextError(self.scope.line_number, "too narrow")

    def add_item(self, item, line_number):
        if self.open_list is None:
            item_list = ItemList()
            self.add(item_list)
            self.open_list = item_list
        item.words = self.notes.put_numbers(item.words, line_number)
        self.open_list.append(item)
        # Only now is the number known, which takes from the room for text.
        check_room(item.text_width(self.scope.width), line_number)
        self.open_words = item.words

    def add_text(self, words, line_number):
        """Continue the open paragraph or item, or start a paragraph."""
        if self.open_words is None:
            paragraph = Paragraph([], self.scope.settings.alignment)
            self.add(paragraph)
            self.open_words = paragraph.words
        self.open_words.extend(self.notes.put_numbers(words, line_number))

    def finish(self):
        """Return the blocks of the text, the notes last.

        Every block must have been closed and every note referred to given.
        """
        if len(self.scopes) > 1:
            message = f"not closed: {self.scope.block.name}"
            raise TextError(self.scope.line_number, message)
        if unknown := self.notes.first_unknown():
            message = f"unknown note: {unknown.label}"
            raise TextError(unknown.line_number, message)
        return [*self.scopes[0].content, self.notes]


def read_line(builder, line, number):
    """Add what a line outside of verbatim blocks and tables stands for."""
    if is_directive(line):
        builder.add_directive(parse_directive(line, number), number)
    elif heading := parse_heading(line):
        builder.add_heading(heading, number)
    elif item := parse_item(line):
        builder.add_item(item, number)
    elif line.strip(BLANKS):
        builder.add_text(line.split(), number)
    else:
        builder.end_open_blocks()


def split_blocks(text, width):
    """Return the blocks of the text and its headings, both in their order.

    Raise TextError for a text that cannot be laid out to the width.
    """
    builder = BlockBuilder(width)
    for number, line in enumerate(text.splitlines(), start=1):
        if builder.in_verbatim():
            builder.add_verbatim_line(line, number)
        elif builder.in_table():
            builder.add_table_line(builder.put_values(line, number), number)
        else:
            read_line(builder, builder.put_values(line, number), number)
    return builder.finish(), builder.headings


def join_parts(parts):
    """Return the printed lines of the parts, set apart by empty lines."""
    return "".join(line + "\n" for line in set_apart(parts))


def render(text, width=WIDTH, page=None):
    """Return the printed form of the text, or raise TextError.

    With a page length, the lines are cut into pages.
    """
    blocks, _ = split_blocks(text, width)
    parts = [block.lines(width) for block in blocks]
    if page is not None:
        # The pages are cut from the whole output, then printed as one part.
        parts = [paginate(set_apart(parts), page, width)]
    return join_parts(parts)
