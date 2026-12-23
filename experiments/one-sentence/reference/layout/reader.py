"""Reading the marked-up text into parts."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from parts import (
    Block, Box, Columns, Contents, Heading, Item, ItemList, Notes, Paragraph,
    Part, Quote, Rule, Table, Verbatim, stack,
)
from text import STEP

NAME = r"[A-Za-z][A-Za-z0-9-]{0,19}"
HEADING = re.compile(r"(#{1,3})[ \t]+([^ \t].*)")
ITEM = re.compile(r"((?:  ){0,2})([-+])[ \t]+([^ \t].*)")
DIRECTIVE = re.compile(r"(\.[A-Za-z][^ \t]*)(.*)")
VALUE = re.compile(r"\{\{|\{(" + NAME + r")\}" if STEP >= 18 else r"\{(" + NAME + r")\}")
REFERENCE = re.compile(r"\[\^(" + NAME + r")\]")
END = re.compile(r"\.end[ \t]*")
NARROWEST = 8

BLOCKS = {
    ".box": Box, ".verbatim": Verbatim, ".columns": Columns,
    ".table": Table, ".quote": Quote,
}
INTRODUCED = {
    ".rule": 4, ".align": 6, ".box": 7, ".end": 7, ".verbatim": 9, ".set": 10,
    ".columns": 11, ".next": 11, ".table": 12, ".toc": 13, ".quote": 15,
    ".note": 16, ".numbering": 17,
}
ARGUMENTS = {
    ".rule": r"", ".align": r"left|right|center|justify", ".box": r".*",
    ".end": r"", ".verbatim": r"", ".set": r"[^ ]+ .+", ".columns": r"[234]",
    ".next": r"", ".table": r"", ".toc": r"[123]?", ".quote": r".*",
    ".note": r"[^ ]+ .+", ".numbering": r"on|off",
}


class TextError(Exception):
    """An error in the text, with the line it is reported for."""

    def __init__(self, line_number: int, message: str) -> None:
        super().__init__(f"line {line_number}: {message}")
        self.line_number = line_number


@dataclass(frozen=True)
class Settings:
    """What directives change for the text after them."""

    align: str = "left"
    numbering: bool = False
    values: dict[str, str] = field(default_factory=dict)


@dataclass
class OpenBlock:
    """A block that is not closed yet."""

    name: str
    line_number: int
    block: Block
    outer_settings: Settings


@dataclass
class Reader:
    """Reads a text line by line."""

    width: int
    settings: Settings = field(default_factory=Settings)
    parts: list[Part] = field(default_factory=list)
    open_blocks: list[OpenBlock] = field(default_factory=list)
    headings: list[Heading] = field(default_factory=list)
    counts: list[int] = field(default_factory=lambda: [0, 0, 0])
    notes: dict[str, str] = field(default_factory=dict)
    numbers: dict[str, int] = field(default_factory=dict)
    first_references: list[tuple[int, str]] = field(default_factory=list)
    words: list[str] | None = None
    """The words of the paragraph or item that the next text line continues."""
    item_list: ItemList | None = None
    line_number: int = 0

    @property
    def room(self) -> int:
        """The width at the current place."""
        return self.open_blocks[-1].block.inner_room if self.open_blocks else self.width

    def fail(self, message: str) -> None:
        """Report an error of the current line."""
        raise TextError(self.line_number, message)

    def add(self, part: Part) -> None:
        """Add a part at the current place."""
        (self.open_blocks[-1].block.parts if self.open_blocks else self.parts).append(part)

    def read(self, text: str) -> None:
        """Read the whole text."""
        for self.line_number, line in enumerate(text.split("\n"), 1):
            self.read_line(line)
        errors = [
            TextError(opened.line_number, f"not closed: {opened.name}")
            for opened in self.open_blocks
        ] + [
            TextError(line_number, f"unknown note: {label}")
            for line_number, label in self.first_references
            if label.lower() not in self.notes
        ]
        if errors:
            raise min(errors, key=lambda error: error.line_number)

    def output(self) -> list[str]:
        """Lay out what was read."""
        texts = [self.notes[label] for label in self.numbers]
        return stack([*self.parts, Notes(self.width, texts)])

    def read_line(self, line: str) -> None:
        """Read one line."""
        block = self.open_blocks[-1].block if self.open_blocks else None
        if isinstance(block, Verbatim):
            if END.fullmatch(line):
                self.close()
            else:
                block.raw.append(line)
            return
        if STEP >= 10:
            line = VALUE.sub(self.value, line)
        if isinstance(block, Table):
            if not END.fullmatch(line):
                block.add(line)
                return
            if not block.fits:
                raise TextError(self.open_blocks[-1].line_number, "too narrow")
            self.close()
            return
        directive = DIRECTIVE.fullmatch(line) if STEP >= 4 else None
        heading = HEADING.fullmatch(line) if STEP >= 3 else None
        item = ITEM.fullmatch(line) if STEP >= 5 else None
        if item and item[2] == "+" and STEP < 8:
            item = None
        if directive or heading or not line.split():
            self.words = self.item_list = None
        if directive:
            self.read_directive(directive[1], " ".join(directive[2].split()))
        elif heading:
            self.read_heading(len(heading[1]), " ".join(heading[2].split()))
        elif item:
            self.read_item(len(item[1]) // 2 + 1, item[2] == "+", item[3])
        elif line.split():
            self.read_words(line)

    def value(self, match: re.Match[str]) -> str:
        """Return what stands for a name in braces."""
        if match[0] == "{{":
            return "{"
        found = self.settings.values.get(match[1].lower())
        if found is None and STEP >= 18:
            self.fail(f"unknown value: {match[1]}")
        return match[0] if found is None else found

    def reference(self, match: re.Match[str]) -> str:
        """Return the number that stands for a reference to a note."""
        label = match[1].lower()
        if label not in self.numbers:
            self.numbers[label] = len(self.numbers) + 1
            self.first_references.append((self.line_number, match[1]))
        return f"[{self.numbers[label]}]"

    def split_words(self, text: str) -> list[str]:
        """Return the words of a paragraph or item, references replaced."""
        return (REFERENCE.sub(self.reference, text) if STEP >= 16 else text).split()

    def read_words(self, line: str) -> None:
        """Read a line of ordinary text."""
        if self.words is None:
            paragraph = Paragraph(self.room, self.settings.align)
            self.add(paragraph)
            self.words = paragraph.words
        self.words.extend(self.split_words(line))

    def read_item(self, level: int, numbered: bool, text: str) -> None:
        """Read the first line of a list item."""
        if self.item_list is None:
            self.item_list = ItemList(self.room)
            self.add(self.item_list)
        number = self.item_list.next_number(level) if numbered else None
        item = Item(level, number, self.split_words(text))
        if STEP >= 7 and self.room - len(item.marker) < NARROWEST:
            self.fail("too narrow")
        self.item_list.items.append(item)
        self.words = item.words

    def read_heading(self, level: int, title: str) -> None:
        """Read a heading."""
        if self.settings.numbering:
            self.counts[level - 1] += 1
            self.counts[level:] = [0] * (3 - level)
            title = ".".join(map(str, self.counts[:level])) + " " + title
        heading = Heading(self.room, level, title, self.line_number)
        self.headings.append(heading)
        self.add(heading)

    def read_directive(self, name: str, argument: str) -> None:
        """Read a directive."""
        if INTRODUCED.get(name, STEP + 1) > STEP:
            self.fail(f"unknown directive: {name}")
        if not re.fullmatch(ARGUMENTS[name], argument):
            self.fail(f"bad argument: {name}")
        if name in BLOCKS:
            self.open(name, argument)
        elif name == ".end":
            self.close()
        elif name == ".next":
            self.next_column()
        elif name == ".rule":
            self.add(Rule(self.room))
        elif name == ".toc":
            self.add(Contents(self.room, int(argument or "3"), self.headings))
        elif name == ".align":
            self.settings = replace(self.settings, align=argument)
        elif name == ".numbering":
            self.settings = replace(self.settings, numbering=argument == "on")
        else:
            self.define(name, *argument.split(" ", 1))

    def define(self, directive: str, name: str, text: str) -> None:
        """Give a value or a note its name."""
        if not re.fullmatch(NAME, name):
            self.fail(f"bad name: {name}")
        key = name.lower()
        if directive == ".set":
            self.settings = replace(self.settings, values={**self.settings.values, key: text})
            return
        if key in self.notes:
            self.fail(f"note given twice: {name}")
        self.notes[key] = text

    def open(self, name: str, argument: str) -> None:
        """Open a block."""
        block = BLOCKS[name](self.room, argument)
        if block.inner_room < NARROWEST:
            self.fail("too narrow")
        self.add(block)
        self.open_blocks.append(OpenBlock(name, self.line_number, block, self.settings))

    def close(self) -> None:
        """Close the innermost block."""
        if not self.open_blocks:
            self.fail("nothing to end")
        self.settings = self.open_blocks.pop().outer_settings

    def next_column(self) -> None:
        """Go on to the next column of the innermost block."""
        block = self.open_blocks[-1].block if self.open_blocks else None
        if not isinstance(block, Columns):
            self.fail("no columns here")
        if len(block.finished) + 1 == block.count:
            self.fail("too many columns")
        block.advance()
