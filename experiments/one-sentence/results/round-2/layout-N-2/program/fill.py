"""Fitting text into lines of a limited width."""

ELLIPSIS = "..."


def cut_word(word, width):
    """Cut a word into pieces of at most `width` characters.

    Every piece but the last is `width` long and ends in `-`. A word that fits
    is one piece. `width` is at least 2.
    """
    pieces = []
    while len(word) > width:
        pieces.append(word[:width - 1] + "-")
        word = word[width - 1:]
    return [*pieces, word]


def shorten(text, room):
    """Fit text that has to stay on one line into `room` characters."""
    if len(text) <= room:
        return text
    if room <= len(ELLIPSIS):
        return ELLIPSIS[:room]
    return text[:room - len(ELLIPSIS)] + ELLIPSIS


def fits(line, word, width):
    return len(line) + 1 + len(word) <= width


def fill_words(words, width):
    """Put as many words on each line as fit, with one space between them."""
    pieces = [piece for word in words for piece in cut_word(word, width)]
    lines = []
    for piece in pieces:
        if lines and fits(lines[-1], piece, width):
            lines[-1] += " " + piece
        else:
            lines.append(piece)
    return lines
