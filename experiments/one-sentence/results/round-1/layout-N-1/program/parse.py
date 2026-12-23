"""Read the structure of the input text."""
import re
from dataclasses import dataclass
from itertools import groupby

from errors import TextError

BLANKS = " \t"
HEADING = re.compile(f"(#{{1,3}})[{BLANKS}](.*)")
# Two spaces of indentation for each level below the first, then "-" for a
# bullet or "+" for a number.
ITEM = re.compile(f"((?:  ){{0,2}})([-+])[{BLANKS}](.*)")
DIRECTIVE = re.compile(f"[.]([A-Za-z][^{BLANKS}]*)(.*)")


@dataclass
class Word:
    """A word of running text, with the number of the line it stands in."""

    text: str
    line_number: int


@dataclass
class Paragraph:
    words: list[Word]


@dataclass
class Item:
    line_number: int
    level: int
    numbered: bool
    words: list[Word]


@dataclass
class ItemList:
    items: list[Item]


@dataclass
class Heading:
    line_number: int
    level: int
    title: str


@dataclass
class Verbatim:
    """The lines inside a verbatim block, as they are to be printed."""

    lines: list[str]


@dataclass
class Table:
    """The rows inside a table block, each the list of its cells."""

    line_number: int
    rows: list[list[str]]


@dataclass
class Directive:
    line_number: int
    name: str
    argument: str


def is_blank(line):
    return not line.strip(BLANKS)


def read_heading(line_number, line):
    """Return the heading the line stands for, or None if it is none."""
    match = HEADING.match(line)
    words = match[2].split() if match else []
    if not words:
        return None
    return Heading(line_number, len(match[1]), " ".join(words))


def read_words(line_number, text):
    return [Word(word, line_number) for word in text.split()]


def read_item(line_number, line):
    """Return the list item the line starts, or None if it starts none."""
    match = ITEM.match(line)
    words = read_words(line_number, match[3]) if match else []
    if not words:
        return None
    level = len(match[1]) // 2 + 1
    return Item(line_number, level, match[2] == "+", words)


def read_directive(line_number, line):
    """Return the directive the line stands for, or None if it is none."""
    match = DIRECTIVE.match(line)
    if not match:
        return None
    return Directive(line_number, match[1], " ".join(match[2].split()))


def is_text_line(numbered_line):
    line_number, line = numbered_line
    return not (is_blank(line) or read_heading(line_number, line)
                or DIRECTIVE.match(line))


def read_single_line(line_number, line):
    """Return the block a line outside paragraphs is, or None if it is blank."""
    return (read_heading(line_number, line)
            or read_directive(line_number, line))


def take_block(numbered_lines):
    """Take the lines of a block whose lines are not read as usual.

    Return those inside it and the directive that ends it. The lines up to and
    including the closing one are taken from the iterator. If there is none,
    all of them are taken and the end is None.
    """
    lines = []
    for line_number, line in numbered_lines:
        if line.rstrip(BLANKS) == ".end":
            return lines, Directive(line_number, "end", "")
        lines.append(line)
    return lines, None


def read_verbatim(numbered_lines):
    """Yield the content of a verbatim block and the directive that ends it."""
    lines, end = take_block(numbered_lines)
    yield Verbatim([line.rstrip(BLANKS).replace("\t", "    ")
                    for line in lines])
    if end:
        yield end


def read_row(line):
    """Return the cells of a table row, the blanks in each tidied."""
    return [" ".join(cell.split()) for cell in line.split("|")]


def read_table(line_number, numbered_lines):
    """Yield the table that starts in the given line and its end directive.

    A table that is not closed yields nothing: it is never laid out.
    """
    lines, end = take_block(numbered_lines)
    if end:
        yield Table(line_number, [read_row(line) for line in lines
                                  if not is_blank(line)])
        yield end


def read_content(directive, raw_lines, rewritten_lines):
    """Yield the content of the block if its lines are not read as usual.

    Values are put into the rows of a table, but not into verbatim text.
    """
    if directive.name == "verbatim":
        yield from read_verbatim(raw_lines)
    elif directive.name == "table":
        yield from read_table(directive.line_number, rewritten_lines)


def read_text_blocks(numbered_lines):
    """Yield the paragraph and then the list that neighbouring text lines form.

    Either of the two may be missing. A line that starts no item belongs to the
    item above it, or to the paragraph if there is none.
    """
    paragraph_words = []
    items = []
    for line_number, line in numbered_lines:
        item = read_item(line_number, line)
        if item:
            items.append(item)
        elif items:
            items[-1].words.extend(read_words(line_number, line))
        else:
            paragraph_words.extend(read_words(line_number, line))
    if paragraph_words:
        yield Paragraph(paragraph_words)
    if items:
        yield ItemList(items)


def read_single_lines(group, raw_lines, rewritten_lines):
    """Yield what the lines of a group outside paragraphs stand for.

    A verbatim or table block takes its lines straight from all raw or
    rewritten lines, so that they are not read as anything else. This works
    because the group reads from them only one line at a time.
    """
    for line_number, line in group:
        element = read_single_line(line_number, line)
        if element:
            yield element
        if isinstance(element, Directive):
            yield from read_content(element, raw_lines, rewritten_lines)


def rewrite_lines(numbered_lines, rewrite, errors):
    """Yield the numbered lines as rewrite returns them, up to its first error.

    That error is added to the errors instead of being raised. Lines are read
    ahead, so it must wait for what stands above its line to be handled.
    """
    for line_number, line in numbered_lines:
        try:
            yield line_number, rewrite(line_number, line)
        except TextError as error:
            errors.append(error)
            return


def blocks(text, rewrite=lambda line_number, line: line):
    """Yield the elements of the text in order.

    They are paragraphs, lists, headings, directives, verbatim contents and
    tables.
    Each line outside verbatim contents is read as rewrite returns it. It is
    rewritten only after all directives above it have been yielded, so that
    these can decide how.
    A TextError of rewrite is raised after all elements above its line.
    """
    numbered_lines = enumerate(text.splitlines(), start=1)
    errors = []
    # Lazy, and sharing its source with the reader of verbatim contents.
    # The reader of tables takes its lines from here.
    rewritten_lines = rewrite_lines(numbered_lines, rewrite, errors)
    for is_text, group in groupby(rewritten_lines, is_text_line):
        if is_text:
            yield from read_text_blocks(group)
        else:
            yield from read_single_lines(
                group, numbered_lines, rewritten_lines)
    if errors:
        raise errors[0]
