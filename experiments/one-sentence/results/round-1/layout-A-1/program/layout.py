"""Helpers for laying out lines that are shared by the kinds of blocks."""

BLANKS = " \t"
ELLIPSIS = "..."
# What ends each piece of a cut word but the last one.
CUT_MARK = "-"


def shorten(text, room):
    """Return the text fit for one line of the room, marking what is cut off."""
    if len(text) <= room:
        return text
    if room <= len(ELLIPSIS):
        return ELLIPSIS[:room]
    return text[:room - len(ELLIPSIS)] + ELLIPSIS


def indent(level):
    """Return two spaces for each level below the first."""
    return "  " * (level - 1)


def set_apart(parts):
    """Return the lines of the parts, one empty line between neighbouring ones.

    A part without lines leaves no trace.
    """
    lines = []
    for part in parts:
        if part and lines:
            lines.append("")
        lines.extend(part)
    return lines


def block_lines(blocks, width):
    """Return the lines of blocks that stand below one another in the width."""
    return set_apart(block.lines(width) for block in blocks)


def cut_word(word, width):
    """Cut a word into pieces that fit the width.

    Every piece but the last is as wide as the width and ends in "-"; the last
    one is the rest of the word, which may fill the width without a "-".
    """
    pieces = []
    while len(word) > width:
        pieces.append(word[:width - 1] + CUT_MARK)
        word = word[width - 1:]
    return [*pieces, word]


def fill_words(words, width):
    """Return the words as lines of at most the width."""
    lines = []
    line = ""
    for word in words:
        if line and len(line) + 1 + len(word) <= width:
            line += " " + word
            continue
        if line:
            lines.append(line)
        *full_lines, line = cut_word(word, width)
        lines.extend(full_lines)
    if line:
        lines.append(line)
    return lines


def hanging_lines(start, words, width):
    """Return the filled words behind the start, further lines under the first.

    There must be at least one word.
    """
    first, *further = fill_words(words, width - len(start))
    further_start = " " * len(start)
    return [start + first, *(further_start + line for line in further)]
