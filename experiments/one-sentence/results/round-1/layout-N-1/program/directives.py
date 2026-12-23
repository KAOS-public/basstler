"""Carry out the directives of the text.

Each directive is a function of its argument and the settings, which it may
change. It returns the lines to print, the Block it starts, END if it ends one,
NEXT if it goes on to the next column, or None if the argument is missing,
unwanted or not allowed.
"""
from functools import partial

from align import ALIGNMENTS
from box import MARGIN, draw_box
from columns import column_width, draw_columns
from contents import lay_out_contents
from errors import TextError
from names import BadName, name_key
from nesting import Block
from notes import GivenTwice
from quote import MARGIN as QUOTE_MARGIN
from quote import draw_quote

# What a directive returns to end the innermost open block.
END = object()
# What a directive returns to go on to the next column.
NEXT = object()
# The numbers of columns a block may have, by how the text writes them.
COLUMN_COUNTS = {"2": 2, "3": 3, "4": 4}
# The deepest level a table of contents lists, by the argument of .toc.
CONTENTS_DEPTHS = {"": 3, "1": 1, "2": 2, "3": 3}
# Whether headings are numbered, by the argument of .numbering.
NUMBERING_STATES = {"on": True, "off": False}


def rule(argument, settings):
    return None if argument else ["-" * settings.width]


def align(argument, settings):
    if argument not in ALIGNMENTS:
        return None
    settings.alignment = argument
    return []


def numbering(argument, settings):
    state = NUMBERING_STATES.get(argument)
    if state is None:
        return None
    settings.numbering = state
    return []


def set_value(argument, settings):
    name, _, value = argument.partition(" ")
    if not value:
        return None
    settings.values = {**settings.values, name_key(name): value}
    return []


def note(argument, settings):
    name, _, text = argument.partition(" ")
    if not text:
        return None
    settings.notes.define(name, text)
    return []


def toc(argument, settings):
    deepest = CONTENTS_DEPTHS.get(argument)
    if deepest is None:
        return None
    return lay_out_contents(settings.headings, deepest, settings.width)


def box(argument, settings):
    return Block(MARGIN, partial(draw_box, title=argument,
                                 width=settings.width))


def quote(argument, settings):
    return Block(QUOTE_MARGIN, partial(draw_quote, author=argument,
                                       width=settings.width))


def columns(argument, settings):
    count = COLUMN_COUNTS.get(argument)
    if count is None:
        return None
    width = column_width(settings.width, count)
    return Block(settings.width - width,
                 partial(draw_columns, width=width), columns=count)


def next_column(argument, settings):
    return None if argument else NEXT


def parsed_block(argument, settings):
    # The parser reads the content; the block adds nothing around it.
    return None if argument else Block(0, list)


def end(argument, settings):
    return None if argument else END


DIRECTIVES = {"rule": rule, "align": align, "set": set_value, "box": box,
              "columns": columns, "next": next_column,
              "verbatim": parsed_block, "table": parsed_block, "end": end,
              "toc": toc, "quote": quote, "note": note,
              "numbering": numbering}


def carry_out(directive, settings):
    """Return what the directive stands for, or raise its TextError."""
    shown = f".{directive.name}"
    if directive.name not in DIRECTIVES:
        raise TextError(directive.line_number, f"unknown directive: {shown}")
    try:
        result = DIRECTIVES[directive.name](directive.argument, settings)
    except BadName as error:
        raise TextError(directive.line_number, f"bad name: {error}") from error
    except GivenTwice as error:
        raise TextError(
            directive.line_number, f"note given twice: {error}") from error
    if result is None:
        raise TextError(directive.line_number, f"bad argument: {shown}")
    return result
