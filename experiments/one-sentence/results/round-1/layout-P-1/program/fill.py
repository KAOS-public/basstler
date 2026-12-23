"""Fills words into lines of a limited width."""


def fill(words, width):
    """Return lines of at most width characters holding the words in order.

    A word longer than the width starts on a new line and is cut into pieces,
    one to a line; the words after it follow the last piece. The width must be
    at least 2.
    """
    lines = []
    current = ""
    for word in words:
        if current and fits(current, word, width):
            current += " " + word
            continue
        if current:
            lines.append(current)
        *full_lines, current = cut(word, width)
        lines.extend(full_lines)
    if current:
        lines.append(current)
    return lines


def hanging_lines(start, words, width):
    """Return lines of the words behind the start, filled into the width.

    Further lines begin under the first word. The width must leave at least 2
    characters behind the start.
    """
    first, *others = fill(words, width - len(start))
    under_first_word = " " * len(start)
    return [start + first, *(under_first_word + line for line in others)]


def fits(line, word, width):
    return len(line) + 1 + len(word) <= width


def cut(word, width):
    """Cut the word into pieces of at most width characters.

    Every piece but the last is width - 1 characters of the word and a hyphen.
    A word that is not longer than the width is its own single piece.
    """
    step = width - 1
    # A piece starts here as long as what is left does not fit in one line.
    starts = range(0, len(word) - width, step)
    hyphenated = [word[start:start + step] + "-" for start in starts]
    return [*hyphenated, word[len(starts) * step:]]
