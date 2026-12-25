"""Turns marked-up text into lines of plain text of a given width."""

import re
from itertools import groupby, takewhile
from operator import itemgetter

import directives
from alignment import ALIGNMENTS
from blocks import Block, as_written
from contents import Contents, outline
from notes import Notes
from numbering import Numbering
from shortening import shorten
from values import Unknown, Values

WIDTH = 60
# One to three "#" in the first column, blanks, and at least one word.
HEADING = re.compile(r"(#{1,3})\s+(\S.*)")
# 0, 2 or 4 spaces, "-" or "+" (numbered), blanks, and at least one word.
ITEM = re.compile(r"((?:  ){0,2})([-+])\s+(\S.*)")
# The character of the line below a title, for the levels that have one.
UNDERLINES = {1: "=", 2: "-"}
# The blocks whose lines are not read as markup, and the kind of their lines.
RAW_KINDS = {".verbatim": "verbatim", ".table": "row"}
# How the lines of these kinds go into their block, one by one.
KEPT_LINES = {"verbatim": as_written, "row": str}


def render(text, width=WIDTH):
    """Return the printed lines for the whole input text.

    Raises directives.TextError for the first mistake in the text.
    """
    lines, _ = read_twice(text, width)
    return lines


def render_outline(text, width=WIDTH):
    """Return the lines of the overview of the headings of the text.

    The text is laid out as for render, so it raises the same errors.
    """
    _, headings = read_twice(text, width)
    return outline(headings, width)


def read_twice(text, width):
    """Return the printed lines and the headings of the text."""
    first_reading = Contents()
    lay_out(text, width, first_reading)
    lines = lay_out(text, width, Contents(first_reading.found))
    return lines, first_reading.found


def lay_out(text, width, contents):
    """Read the text once, adding its headings to the contents."""
    values = Values()
    notes = Notes()
    # Blocks copy the settings, but all of them share the one set of values,
    # the one set of notes, the one numbering and the one table of contents.
    settings = {"align": "left", "values": values, "notes": notes,
                "numbering": Numbering(), "contents": contents}
    open_blocks = [Block(width, settings)]
    lines = kinds(text.splitlines(), values)
    for kind, group in groupby(lines, key=itemgetter(0)):
        add_group(kind, ((number, line) for _, number, line in group),
                  open_blocks)
    directives.check_all_closed(open_blocks)
    directives.check_all_known(notes)
    open_blocks[0].add(notes_part(notes, width))
    return open_blocks[0].lines


def kinds(lines, values):
    """Yield the kind, the number and the text of each line.

    The lines inside a verbatim block are all of the kind "verbatim", those
    inside a table of the kind "row". Values are put into all lines but the
    verbatim ones, and into the rows only after looking for their ".end". A
    line is only read when it is asked for, so that it gets the values set by
    the lines before it.

    A line with an unknown value ends the reading. It is yielded with the kind
    "unknown value" and the name as its text, not raised here: the lines before
    it may still be waiting to be added, and their errors come first.
    """
    raw_kind = None  # Set inside the blocks of RAW_KINDS.
    for line_number, line in enumerate(lines, start=1):
        inside = raw_kind and line.rstrip() != ".end"
        try:
            if not inside or raw_kind == "row":
                line = values.put_in(line)
        except Unknown as error:
            yield "unknown value", line_number, str(error)
            return
        if inside:
            yield raw_kind, line_number, line
        else:
            kind = kind_of(line)
            raw_kind = (RAW_KINDS.get(line.split()[0])
                        if kind == "directive" else None)
            yield kind, line_number, line


def add_group(kind, group, open_blocks):
    """Add the numbered lines of one kind that follow each other.

    Each directive must be run before the next line is taken from the group,
    as it may set a value for that line.
    """
    if kind == "heading":
        for line_number, line in group:
            add_heading(line_number, line, open_blocks[-1])
    elif kind == "directive":
        for line_number, line in group:
            directives.run(line, line_number, open_blocks)
    elif kind in KEPT_LINES:
        # Not added as parts: no empty lines come between these lines.
        open_blocks[-1].lines.extend(
            KEPT_LINES[kind](line) for _, line in group)
    elif kind == "words":
        add_words(list(group), open_blocks[-1])
    elif kind == "unknown value":
        line_number, name = next(group)
        raise directives.TextError(line_number, f"unknown value: {name}")


def add_words(numbered, block):
    """Add the paragraph and list of the numbered lines into the block."""
    notes = block.settings["notes"]
    numbered = [(line_number, notes.put_numbers(line_number, line))
                for line_number, line in numbered]
    for part in paragraph_and_list(
            numbered, block.width, block.settings["align"]):
        block.add(part)


def notes_part(notes, width):
    """Return the last part of the output, empty without any reference."""
    printed = [line
               for line_number, marker, words in notes.referred()
               for line in item(line_number, marker, words, width)]
    return ["-" * 10, *printed] if printed else []


def kind_of(line):
    if is_blank(line):
        return "blank"
    if directives.is_directive(line):
        return "directive"
    return "heading" if HEADING.fullmatch(line) else "words"


def paragraph_and_list(numbered, width, alignment):
    """Yield the paragraph before the first item and the list from it on.

    Either of the two may be missing.
    """
    before = [line for _, line in takewhile(
        lambda pair: not ITEM.fullmatch(pair[1]), numbered)]
    if before:
        yield ALIGNMENTS[alignment](fill(words_of(before), width), width)
    if len(before) < len(numbered):
        yield bullet_list(numbered[len(before):], width)


def words_of(lines):
    return [word for line in lines for word in line.split()]


def bullet_list(numbered, width):
    """Return the printed items; the first line must be an item."""
    return [printed
            for line_number, marker, words in marked(items(numbered))
            for printed in item(line_number, marker, words, width)]


def items(numbered):
    """Return the first line number, indentation, sign and words of each item.
    """
    found = []
    for line_number, line in numbered:
        match = ITEM.fullmatch(line)
        if match:
            indent, sign, rest = match.groups()
            found.append((line_number, indent, sign, rest.split()))
        else:
            found[-1][-1].extend(line.split())
    return found


def marked(found):
    """Yield the first line number, printed marker and words of each item.

    The items must be those of one whole list, as its numbers are counted here.
    """
    last_numbers = {}  # By the length of the indentation.
    for line_number, indent, sign, words in found:
        level = len(indent)
        forget_deeper(last_numbers, level)
        mark = "-"
        if sign == "+":
            last_numbers[level] = last_numbers.get(level, 0) + 1
            mark = f"{last_numbers[level]}."
        yield line_number, f"{indent}{mark} ", words


def forget_deeper(last_numbers, level):
    """Let the numbering start anew on all levels below the given one."""
    for deeper in [known for known in last_numbers if known > level]:
        del last_numbers[deeper]


def item(line_number, marker, words, width):
    """Return an item or note, further lines starting under the first word."""
    room = width - len(marker)
    directives.check_room(room, line_number)
    first, *others = fill(words, room)
    return [marker + first] + [" " * len(marker) + line for line in others]


def add_heading(line_number, line, block):
    """Print a heading line into the block and note it in the contents."""
    marks, rest = HEADING.fullmatch(line).groups()
    level = len(marks)
    title = block.settings["numbering"].numbered(level, " ".join(rest.split()))
    block.settings["contents"].add(line_number, level, title)
    block.add(underlined(level, shorten(title, block.width)))


def underlined(level, title):
    """Return the title, underlined as its level asks."""
    underline = UNDERLINES.get(level)
    return [title, underline * len(title)] if underline else [title]


def is_blank(line):
    return not line.strip()


def fill(words, width):
    """Put as many words on each line as fit into the width."""
    lines = []
    current = ""
    for word in words:
        if current and len(current) + 1 + len(word) <= width:
            current += " " + word
            continue
        if current:
            lines.append(current)
        *full, current = cut(word, width)
        lines.extend(full)
    if current:
        lines.append(current)
    return lines


def cut(word, width):
    """Split a word into pieces no longer than the width, which is at least 2.

    Every piece but the last is as long as the width and ends in "-".
    """
    pieces = []
    while len(word) > width:
        pieces.append(word[:width - 1] + "-")
        word = word[width - 1:]
    return [*pieces, word]
