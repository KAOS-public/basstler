"""The directives of a marked-up text, such as ".rule".

A directive is a function that takes its argument, the number of its line and
the open blocks, which it may change. It returns False, having done nothing, if
the argument is missing, unwanted or not allowed, and True otherwise.
"""

from functools import partial

from alignment import ALIGNMENTS
from blocks import TextError
from boxes import SIDES, box
from names import read_name
from quotes import MARK, quote
from tables import cells_of
from toc import contents_lines

# What a tab in a verbatim block is printed as.
TAB = " " * 4
# The numbers of columns that ".columns" accepts, as written.
COLUMN_COUNTS = ("2", "3", "4")
# The arguments of ".numbering" and whether each of them numbers headings.
NUMBERING = {"on": True, "off": False}
# The arguments of ".toc" and the lowest level of heading each of them lists.
TOC_DEPTHS = {"": 3, "1": 1, "2": 2, "3": 3}


def is_directive(line):
    """Tell whether the line starts with a dot and a letter."""
    return line.startswith(".") and line[1:2].isalpha()


def run_directive(line_number, line, blocks):
    """Carry out the directive on the line or raise TextError."""
    name, *words = line.split()
    if name not in DIRECTIVES:
        raise TextError(line_number, "unknown directive", name)
    if not DIRECTIVES[name](" ".join(words), line_number, blocks):
        raise TextError(line_number, "bad argument", name)


def rule(argument, line_number, blocks):
    """Print a full line of "-"; no argument is allowed."""
    if argument:
        return False
    blocks.add(["-" * blocks.layout.width])
    return True


def table_of_contents(argument, line_number, blocks):
    """List the headings; the argument is the last level and may be empty."""
    if argument not in TOC_DEPTHS:
        return False
    depth = TOC_DEPTHS[argument]
    width = blocks.layout.width
    blocks.add(contents_lines(blocks.contents, depth, width))
    return True


def align(argument, line_number, blocks):
    """Set how the following paragraphs are aligned; print nothing."""
    if argument not in ALIGNMENTS:
        return False
    blocks.layout.align = ALIGNMENTS[argument]
    return True


def set_numbering(argument, line_number, blocks):
    """Number the following headings or not; print nothing."""
    if argument not in NUMBERING:
        return False
    blocks.layout.number_headings = NUMBERING[argument]
    return True


def set_value(argument, line_number, blocks):
    """Give a name a value; the argument is the name and then the value."""
    name, _, value = argument.partition(" ")
    if not value:
        return False
    key = read_name(line_number, name)
    blocks.layout.values = {**blocks.layout.values, key: value}
    return True


def define_note(argument, line_number, blocks):
    """Define a note; the argument is its label and then its text."""
    label, _, text = argument.partition(" ")
    if not text:
        return False
    blocks.notes.define(line_number, label, text)
    return True


def start_box(argument, line_number, blocks):
    """Open a box; the argument is its title and may be empty."""
    frame = partial(box, argument, blocks.layout.width)
    blocks.open(".box", line_number, SIDES, frame)
    return True


def start_quote(argument, line_number, blocks):
    """Open a quote; the argument is its author and may be empty."""
    frame = partial(quote, argument, blocks.layout.width - len(MARK))
    blocks.open(".quote", line_number, len(MARK), frame)
    return True


def start_columns(argument, line_number, blocks):
    """Open a block of columns; the argument is their number."""
    if argument not in COLUMN_COUNTS:
        return False
    blocks.open_columns(".columns", line_number, int(argument))
    return True


def next_column(argument, line_number, blocks):
    """Go on to the next column; no argument is allowed."""
    if argument:
        return False
    blocks.next_column(line_number)
    return True


def start_verbatim(argument, line_number, blocks):
    """Open a verbatim block; no argument is allowed."""
    if argument:
        return False
    blocks.open_verbatim(".verbatim", line_number)
    return True


def start_table(argument, line_number, blocks):
    """Open a table; no argument is allowed."""
    if argument:
        return False
    blocks.open_table(".table", line_number)
    return True


def end(argument, line_number, blocks):
    """Close the innermost open block; no argument is allowed."""
    if argument:
        return False
    blocks.close(line_number)
    return True


def read_verbatim_line(line_number, line, blocks):
    """Add a line of a verbatim block, or close the block at its ".end"."""
    if closes_raw_block(line):
        blocks.close(line_number)
    else:
        blocks.add([line.rstrip().replace("\t", TAB)])


def read_table_line(line_number, line, blocks):
    """Add a row to a table, or close the table at its ".end".

    Blank lines are no rows.
    """
    if closes_raw_block(line):
        blocks.close(line_number)
    elif line.split():
        blocks.add(cells_of(line))


def closes_raw_block(line):
    """Tell whether the line ends a verbatim block or a table.

    Only ".end" in the first column has a meaning there.
    """
    return line.rstrip() == ".end"


DIRECTIVES = {
    ".rule": rule,
    ".toc": table_of_contents,
    ".align": align,
    ".set": set_value,
    ".numbering": set_numbering,
    ".note": define_note,
    ".box": start_box,
    ".quote": start_quote,
    ".columns": start_columns,
    ".next": next_column,
    ".verbatim": start_verbatim,
    ".table": start_table,
    ".end": end,
}
