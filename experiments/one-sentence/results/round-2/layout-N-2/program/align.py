"""Aligning the filled lines of a paragraph to a width.

Each alignment takes the lines of one paragraph, none longer than the width and
with one space between their words, and returns the lines to print.
"""


def align_left(lines, width):
    return lines


def align_right(lines, width):
    return [line.rjust(width) for line in lines]


def align_center(lines, width):
    # Not str.center: of an odd free space, the smaller half has to be left.
    return [" " * ((width - len(line)) // 2) + line for line in lines]


def stretch(line, width):
    """Widen the gaps between the words, the left ones first, up to `width`."""
    first, *others = line.split(" ")
    if not others:
        return line
    spaces = width - len(line) + len(others)
    size, wider = divmod(spaces, len(others))
    return first + "".join(
        " " * (size + (gap < wider)) + word for gap, word in enumerate(others)
    )


def align_justify(lines, width):
    return [stretch(line, width) for line in lines[:-1]] + lines[-1:]


# The names that `.align` takes.
ALIGNMENTS = {
    "left": align_left,
    "right": align_right,
    "center": align_center,
    "justify": align_justify,
}
