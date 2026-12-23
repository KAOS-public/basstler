"""The parts of a text that was read, each of which prints itself."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from text import center, fill, hang, justify, shorten

NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?")
COLUMN_GAP = 3
CELL_GAP = 2


@dataclass
class Part:
    """Something that prints lines into a room of a given width."""

    room: int

    def lines(self) -> list[str]:
        """Return the printed lines, none if the part prints nothing."""
        raise NotImplementedError


def stack(parts: list[Part]) -> list[str]:
    """Print parts below each other, one empty line between them."""
    result: list[str] = []
    for part in parts:
        printed = part.lines()
        if not printed:
            continue
        if result:
            result.append("")
        result.extend(line.rstrip(" ") for line in printed)
    return result


@dataclass
class Paragraph(Part):
    """Words filled into aligned lines."""

    align: str
    words: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        filled = fill(self.words, self.room)
        result = []
        for index, words in enumerate(filled):
            text = " ".join(words)
            if self.align == "right":
                text = text.rjust(self.room)
            elif self.align == "center":
                text = center(text, self.room)
            elif self.align == "justify" and index < len(filled) - 1:
                text = justify(words, self.room)
            result.append(text)
        return result


@dataclass
class Heading(Part):
    """A title of level 1 to 3."""

    level: int
    title: str
    line_number: int

    def lines(self) -> list[str]:
        title = shorten(self.title, self.room)
        if self.level == 3:
            return [title]
        return [title, ("=" if self.level == 1 else "-") * len(title)]


@dataclass
class Rule(Part):
    """A line over the full width."""

    def lines(self) -> list[str]:
        return ["-" * self.room]


@dataclass
class Item:
    """One item of a list."""

    level: int
    number: int | None
    words: list[str]

    @property
    def marker(self) -> str:
        """The indentation and the bullet or number."""
        sign = "- " if self.number is None else f"{self.number}. "
        return "  " * (self.level - 1) + sign


@dataclass
class ItemList(Part):
    """Neighbouring items, bulleted or numbered."""

    items: list[Item] = field(default_factory=list)

    def next_number(self, level: int) -> int:
        """Return the number of a numbered item of this level added now."""
        for item in reversed(self.items):
            if item.level < level:
                return 1
            if item.level == level and item.number is not None:
                return item.number + 1
        return 1

    def lines(self) -> list[str]:
        return [
            line
            for item in self.items
            for line in hang(item.marker, item.words, self.room)
        ]


@dataclass
class Contents(Part):
    """The list of all headings up to a level."""

    deepest: int
    headings: list[Heading]

    def lines(self) -> list[str]:
        return [
            shorten("  " * (heading.level - 1) + heading.title, self.room)
            for heading in self.headings
            if heading.level <= self.deepest
        ]


@dataclass
class Notes(Part):
    """The notes that are referred to, in the order of their numbers."""

    texts: list[str]

    def lines(self) -> list[str]:
        if not self.texts:
            return []
        result = ["-" * 10]
        for number, text in enumerate(self.texts, 1):
            result += hang(f"[{number}] ", text.split(), self.room)
        return result


@dataclass
class Block(Part):
    """A part that is closed by ``.end``."""

    argument: str
    parts: list[Part] = field(default_factory=list)

    @property
    def inner_room(self) -> int:
        """The width of the content."""
        return self.room


@dataclass
class Box(Block):
    """Content in a frame."""

    @property
    def inner_room(self) -> int:
        return self.room - 4

    def lines(self) -> list[str]:
        bottom = "+" + "-" * (self.room - 2) + "+"
        top = bottom
        if self.argument:
            top = f"+- {shorten(self.argument, self.room - 5)} "
            top = top.ljust(self.room - 1, "-") + "+"
        content = [f"| {line.ljust(self.inner_room)} |" for line in stack(self.parts)]
        return [top, *content, bottom]


@dataclass
class Quote(Block):
    """Content behind quote signs, with an optional author."""

    @property
    def inner_room(self) -> int:
        return self.room - 2

    def lines(self) -> list[str]:
        content = stack(self.parts)
        if self.argument:
            author = shorten("-- " + self.argument, self.inner_room)
            content.append(author.rjust(self.inner_room))
        return ["> " + line for line in content]


@dataclass
class Columns(Block):
    """Texts side by side."""

    finished: list[list[Part]] = field(default_factory=list)

    @property
    def count(self) -> int:
        """The number of columns."""
        return int(self.argument)

    @property
    def inner_room(self) -> int:
        return (self.room - COLUMN_GAP * (self.count - 1)) // self.count

    def advance(self) -> None:
        """Go on to the next column."""
        self.finished.append(self.parts)
        self.parts = []

    def lines(self) -> list[str]:
        texts = [stack(parts) for parts in [*self.finished, self.parts]]
        return [
            (" " * COLUMN_GAP).join(
                (text[row] if row < len(text) else "").ljust(self.inner_room)
                for text in texts
            )
            for row in range(max(map(len, texts)))
        ]


@dataclass
class Verbatim(Block):
    """Lines printed as written."""

    raw: list[str] = field(default_factory=list)

    def lines(self) -> list[str]:
        return [
            shorten(line.rstrip(" \t").replace("\t", "    "), self.room)
            for line in self.raw
        ]


@dataclass
class Table(Block):
    """Rows of cells in columns."""

    rows: list[list[str]] = field(default_factory=list)

    def add(self, line: str) -> None:
        """Add the row a line describes, if it is not blank."""
        if line.split():
            self.rows.append([" ".join(cell.split()) for cell in line.split("|")])

    @property
    def fits(self) -> bool:
        """Whether columns of one character fit into the room."""
        count = max(map(len, self.rows), default=1)
        return count + CELL_GAP * (count - 1) <= self.room

    def lines(self) -> list[str]:
        if not self.rows:
            return []
        count = max(map(len, self.rows))
        rows = [row + [""] * (count - len(row)) for row in self.rows]
        columns = list(zip(*rows))
        widths = [max(1, *map(len, column)) for column in columns]
        while sum(widths) + CELL_GAP * (count - 1) > self.room:
            widest = max(range(count), key=lambda index: (widths[index], index))
            widths[widest] -= 1
        numeric = [self.is_numeric(column[1:]) for column in columns]
        printed = [
            [
                shorten(cell, width).rjust(width) if right else shorten(cell, width).ljust(width)
                for cell, width, right in zip(row, widths, numeric)
            ]
            for row in rows
        ]
        printed.insert(1, ["-" * width for width in widths])
        return [(" " * CELL_GAP).join(cells) for cells in printed]

    @staticmethod
    def is_numeric(cells: tuple[str, ...]) -> bool:
        """Whether the cells hold numbers and nothing else."""
        filled = [cell for cell in cells if cell]
        return bool(filled) and all(NUMBER.fullmatch(cell) for cell in filled)
