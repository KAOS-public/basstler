"""The ways to set the lines of a paragraph between the two edges.

Each takes the filled lines of one paragraph, their words separated by one
space and none longer than the width, and returns the lines to print.
"""


def left(lines, width):
    return lines


def right(lines, width):
    return [line.rjust(width) for line in lines]


def center(lines, width):
    """Indent by half the free space, rounded down; nothing is added behind."""
    return [" " * ((width - len(line)) // 2) + line for line in lines]


def justify(lines, width):
    """Stretch every line but the last one to the width."""
    return [stretch(line, width) for line in lines[:-1]] + lines[-1:]


def stretch(line, width):
    """Widen the gaps in turn, from the left, until the line has the width.

    A line without a gap stays as it is.
    """
    *words, last = line.split(" ")
    if not words:
        return line
    each, extra = divmod(width - len(line), len(words))
    spaced = [word + " " * (1 + each + (position < extra))
              for position, word in enumerate(words)]
    return "".join(spaced) + last


# Each alignment by the name it has in the text.
ALIGNMENTS = {"left": left, "right": right, "center": center,
              "justify": justify}
