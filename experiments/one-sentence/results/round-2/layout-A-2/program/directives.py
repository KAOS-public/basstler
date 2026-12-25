"""The lines of the text that start with "." and a letter, and their errors."""

from alignment import ALIGNMENTS
from blocks import BLOCKS, Block
from names import BadName
from notes import GivenTwice

# The fewest characters a block or a list item may leave for its text.
NARROWEST = 8


class TextError(Exception):
    """A mistake in the text; reads as "line <number>: <what is wrong>"."""

    def __init__(self, line_number, message):
        super().__init__(f"line {line_number}: {message}")


def check_room(room, line_number):
    if room < NARROWEST:
        raise TextError(line_number, "too narrow")


def rule(argument, width):
    return None if argument else ["-" * width]


def align(argument, settings):
    if argument not in ALIGNMENTS:
        return None
    settings["align"] = argument
    return []


def set_value(argument, settings):
    name, _, value = argument.partition(" ")
    if not value:
        return None
    settings["values"].set(name, value)
    return []


def switch_numbering(argument, settings):
    if argument not in ("on", "off"):
        return None
    settings["numbering"].on = argument == "on"
    return []


def define_note(argument, settings):
    label, _, text = argument.partition(" ")
    if not text:
        return None
    settings["notes"].define(label, text)
    return []


# Each directive by its name. It is called with its argument and the width, and
# returns the lines it prints (maybe none), or None if the argument is missing,
# unwanted or not allowed. It raises BadName for a name that is none.
DIRECTIVES = {".rule": rule}
# The directives that change how the text after them is read or printed. They
# are called with their argument and the settings to change, and return and
# raise as above; define_note also raises GivenTwice.
SETTERS = {".align": align, ".set": set_value,
           ".note": define_note, ".numbering": switch_numbering}


def is_directive(line):
    return line.startswith(".") and line[1:2].isalpha()


def run(line, line_number, open_blocks):
    """Carry out a directive line, or raise TextError.

    open_blocks holds the whole text first and the innermost block last. The
    directive adds to the last one, changes its settings, moves it to its next
    column, or starts or ends a block.
    """
    name, *words = line.split()
    argument = " ".join(words)
    if name in BLOCKS:
        open_blocks.append(
            start_block(name, argument, line_number, open_blocks[-1]))
    elif name == ".end":
        end_block(argument, line_number, open_blocks)
    elif name == ".next":
        next_column(argument, line_number, open_blocks[-1])
    else:
        try:
            printed = obey(name, argument, line_number, open_blocks[-1])
        except BadName as error:
            raise TextError(line_number, f"bad name: {error}") from error
        except GivenTwice as error:
            raise TextError(
                line_number, f"note given twice: {error}") from error
        open_blocks[-1].add(printed)


def start_block(name, argument, line_number, around):
    started = BLOCKS[name](argument, around.width)
    if started is None:
        raise TextError(line_number, f"bad argument: {name}")
    room, frame, column_count = started
    check_room(room, line_number)
    return Block(room, dict(around.settings), name, line_number, frame,
                 column_count=column_count)


def end_block(argument, line_number, open_blocks):
    if argument:
        raise TextError(line_number, "bad argument: .end")
    if len(open_blocks) == 1:
        raise TextError(line_number, "nothing to end")
    ended = open_blocks.pop()
    printed = ended.framed()
    if printed is None:
        raise TextError(ended.line_number, "too narrow")
    open_blocks[-1].add(printed)


def next_column(argument, line_number, block):
    """Go on to the next column of the innermost block."""
    if argument:
        raise TextError(line_number, "bad argument: .next")
    if block.name != ".columns":
        raise TextError(line_number, "no columns here")
    if not block.has_next_column():
        raise TextError(line_number, "too many columns")
    block.next_column()


def obey(name, argument, line_number, block):
    """Return the printed lines of a directive that is not about blocks."""
    if name in DIRECTIVES:
        printed = DIRECTIVES[name](argument, block.width)
    elif name in SETTERS:
        printed = SETTERS[name](argument, block.settings)
    elif name == ".toc":
        printed = block.settings["contents"].listed(argument, block.width)
    else:
        raise TextError(line_number, f"unknown directive: {name}")
    if printed is None:
        raise TextError(line_number, f"bad argument: {name}")
    return printed


def check_all_closed(open_blocks):
    """Raise TextError for the innermost block that was not ended."""
    if len(open_blocks) > 1:
        innermost = open_blocks[-1]
        raise TextError(
            innermost.line_number, f"not closed: {innermost.name}")


def check_all_known(notes):
    """Raise TextError for the first reference to a note that is not defined."""
    unknown = notes.first_unknown()
    if unknown:
        line_number, label = unknown
        raise TextError(line_number, f"unknown note: {label}")
