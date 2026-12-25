"""The ways to align the lines of a paragraph.

Each takes the filled lines of one paragraph, with one space between words, and
the width, and returns the lines to print. No printed line ends in a space.
"""


def left(lines, width):
    """Return the lines as they are."""
    return lines


def right(lines, width):
    """Move every line to the right edge."""
    return [line.rjust(width) for line in lines]


def center(lines, width):
    """Indent every line by half of its free space, rounded down."""
    return [" " * ((width - len(line)) // 2) + line for line in lines]


def justify(lines, width):
    """Stretch every line except the last one to the width."""
    return [stretch(line, width) for line in lines[:-1]] + lines[-1:]


def stretch(line, width):
    """Widen the gaps, from left to right, until the line fills the width.

    A line with a single word has no gap and stays as it is.
    """
    first, *others = line.split(" ")
    if not others:
        return line
    # Every gap gets the same share; the leftmost ones get one space more.
    share, rest = divmod(width - len(line), len(others))
    gaps = [" " * (1 + share + (index < rest)) for index in range(len(others))]
    return first + "".join(gap + word for gap, word in zip(gaps, others))


ALIGNMENTS = {
    "left": left,
    "right": right,
    "center": center,
    "justify": justify,
}
