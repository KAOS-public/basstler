"""Fill words into lines of a width."""


def fill(words, width):
    """Put as many words on each line as fit into the width."""
    lines = []
    line = ""
    for word in words:
        if line and len(line) + 1 + len(word) <= width:
            line += " " + word
            continue
        if line:
            lines.append(line)
        *full_lines, line = cut(word, width)
        lines.extend(full_lines)
    if line:
        lines.append(line)
    return lines


def cut(word, width):
    """Cut a word that is longer than the width into pieces that fit.

    Every piece except the last is as long as the width and ends in "-".
    """
    pieces = []
    while len(word) > width:
        pieces.append(word[:width - 1] + "-")
        word = word[width - 1:]
    return [*pieces, word]


def fill_after(marker, words, width):
    """Fill the words behind the marker, further lines under the first word.

    There must be at least one word.
    """
    first, *others = fill(words, width - len(marker))
    return [marker + first] + [" " * len(marker) + line for line in others]
