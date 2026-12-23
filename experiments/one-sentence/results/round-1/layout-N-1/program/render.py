"""Turn marked-up text into plain text of a fixed width."""
from align import ALIGNMENTS
from directives import END, NEXT, carry_out
from errors import TextError
from fill import fill, hang, shorten
from names import UnknownValue, put_in_values
from nesting import Block, Nesting
from pages import paginate
from parse import Directive, Heading, ItemList, Table, Verbatim, blocks
from parts import end_lines, join_lines
from settings import Settings, room_left
from table import lay_out_table

DEFAULT_WIDTH = 60
# The character of the line below a title, for the levels that have one.
UNDERLINES = {1: "=", 2: "-"}


def render(text, width=DEFAULT_WIDTH, page=None):
    """Return the printed form of the text, each line ended by a newline.

    With page, it is cut into pages of that many lines.
    Raise TextError for an error in the text.
    """
    # A table of contents also lists the headings after it, and its length
    # matters to the blocks around it. So the text is read twice: to find the
    # headings, then to print it with them. Errors show in the first reading.
    _, headings = read_text(text, Settings(width))
    parts, _ = read_text(text, Settings(width, headings=headings))
    lines = join_lines(parts)
    if page is not None:
        lines = paginate(lines, page, width)
    return end_lines(lines)


def read_text(text, settings):
    """Return the printed parts of the text and the headings found in it."""
    nesting = Nesting(settings)
    headings = []

    def rewrite(line_number, line):
        try:
            return put_in_values(line, nesting.settings.values)
        except UnknownValue as error:
            raise TextError(line_number, f"unknown value: {error}") from error

    for element in blocks(text, rewrite):
        if isinstance(element, Directive):
            read_directive(element, nesting)
            continue
        if isinstance(element, Heading):
            element = number_heading(element, nesting.settings)
            headings.append(element)
        nesting.add(lay_out(element, nesting.settings))
    check_end(nesting, settings.notes)
    return [*nesting.parts, settings.notes.lay_out(settings.width)], headings


def check_end(nesting, notes):
    """Raise the first of the errors that show at the end of the text."""
    errors = [nesting.unclosed_error(), notes.missing_error()]
    found = [error for error in errors if error]
    if found:
        raise min(found, key=lambda error: error.line_number)


def read_directive(directive, nesting):
    result = carry_out(directive, nesting.settings)
    if isinstance(result, Block):
        nesting.start(result, directive)
    elif result is NEXT:
        nesting.next_column(directive.line_number)
    elif result is END:
        nesting.end(directive.line_number)
    else:
        nesting.add(result)


def number_heading(heading, settings):
    """Return the heading as it is to be shown, numbered if that is on."""
    if settings.numbering:
        return settings.heading_counts.number(heading)
    return heading


def lay_out(element, settings):
    """Return the printed lines of an element that is no directive."""
    if isinstance(element, Heading):
        return lay_out_heading(element, settings.width)
    if isinstance(element, ItemList):
        return lay_out_list(element, settings)
    if isinstance(element, Verbatim):
        return lay_out_verbatim(element, settings.width)
    if isinstance(element, Table):
        return lay_out_table(element, settings.width)
    return lay_out_paragraph(element, settings)


def lay_out_paragraph(paragraph, settings):
    words = settings.notes.number_words(paragraph.words)
    lines = fill(words, settings.width)
    return ALIGNMENTS[settings.alignment](lines, settings.width)


def lay_out_heading(heading, width):
    title = shorten(heading.title, width)
    underline = UNDERLINES.get(heading.level)
    return [title, underline * len(title)] if underline else [title]


def lay_out_verbatim(verbatim, width):
    """Return each line on its own, shortened if it is wider than the width."""
    return [shorten(line, width) for line in verbatim.lines]


def lay_out_list(item_list, settings):
    items = item_list.items
    return [line for item, marker in zip(items, item_markers(items))
            for line in lay_out_item(item, marker, settings)]


def item_markers(items):
    """Yield for each item of one list what is printed before its words."""
    # The number of the last numbered item of each level that still counts.
    numbers = {}
    for item in items:
        # An item ends the counting of all levels below its own.
        numbers = {level: number for level, number in numbers.items()
                   if level <= item.level}
        if item.numbered:
            numbers[item.level] = numbers.get(item.level, 0) + 1
            yield f"{numbers[item.level]}. "
        else:
            yield "- "


def lay_out_item(item, marker, settings):
    """Return the item behind its marker, further lines under its first word."""
    start = "  " * (item.level - 1) + marker
    room = room_left(settings.width, len(start), item.line_number)
    return hang(start, settings.notes.number_words(item.words), room)
