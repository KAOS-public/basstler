"""Set the filled lines of a paragraph within the width.

Each alignment is a function that takes the lines, none longer than the width,
and returns them as they are printed.
"""


def align_left(lines, width):
    return lines


def align_right(lines, width):
    return [line.rjust(width) for line in lines]


def align_center(lines, width):
    """Indent by the smaller half of the free space; nothing follows a line."""
    return [" " * ((width - len(line)) // 2) + line for line in lines]


def align_justify(lines, width):
    """Stretch every line but the last one to the width."""
    return [*(stretch(line, width) for line in lines[:-1]), *lines[-1:]]


def stretch(line, width):
    """Widen the gaps of the line, the left ones first, until it fits exactly.

    A line with a single word has no gap and is returned as it is.
    """
    first, *others = line.split(" ")
    if not others:
        return line
    spaces, wider_gaps = divmod(width - len(line) + len(others), len(others))
    for position, word in enumerate(others):
        first += " " * (spaces + (position < wider_gaps)) + word
    return first


ALIGNMENTS = {
    "left": align_left,
    "right": align_right,
    "center": align_center,
    "justify": align_justify,
}
