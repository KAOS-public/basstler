"""Place the lines of a paragraph within the width.

The lines come filled: at most the width long, one space between their words.
"""


def align_left(lines, width):
    return lines


def align_right(lines, width):
    return [line.rjust(width) for line in lines]


def align_center(lines, width):
    """Center each line; of an odd free space the smaller half is on the left."""
    return [" " * ((width - len(line)) // 2) + line for line in lines]


def justify(lines, width):
    """Stretch every line but the last to the width."""
    return [justify_line(line, width) for line in lines[:-1]] + lines[-1:]


def justify_line(line, width):
    """Widen the gaps evenly, the leftmost ones taking the spaces left over.

    A line with a single word has no gap and stays as it is.
    """
    *words, last = line.split(" ")
    if not words:
        return line
    added, left_over = divmod(width - len(line), len(words))
    spaced = (word + " " * (1 + added + (index < left_over))
              for index, word in enumerate(words))
    return "".join(spaced) + last


# Each alignment by the name the text gives it.
ALIGNMENTS = {
    "left": align_left,
    "right": align_right,
    "center": align_center,
    "justify": justify,
}
