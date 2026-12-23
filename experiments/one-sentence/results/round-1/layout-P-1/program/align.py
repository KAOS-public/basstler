"""Places the lines of a paragraph within the width.

Every aligner takes the lines of one whole paragraph, none longer than the
width and with single spaces between the words, and returns the printed lines.
No printed line ends in a space.
"""


def align_left(lines, width):
    return lines


def align_right(lines, width):
    return [line.rjust(width) for line in lines]


def align_center(lines, width):
    # str.center() is not used: it may put the larger half on the left.
    return [" " * ((width - len(line)) // 2) + line for line in lines]


def align_justify(lines, width):
    """Stretch every line but the last one to the width."""
    return [*(justify(line, width) for line in lines[:-1]), *lines[-1:]]


def justify(line, width):
    """Widen the gaps of the line until it is as long as the width.

    The missing spaces are shared evenly, and the leftmost gaps take those that
    are left over. A line with a single word stays as it is.
    """
    first, *others = line.split(" ")
    if not others:
        return line
    share, left_over = divmod(width - len(line), len(others))
    gaps = (" " * (1 + share + (index < left_over))
            for index in range(len(others)))
    return first + "".join(gap + word for gap, word in zip(gaps, others))


# The aligner of each alignment by its name.
ALIGNERS = {
    "left": align_left,
    "right": align_right,
    "center": align_center,
    "justify": align_justify,
}
