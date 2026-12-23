"""Fill words into lines of a given width."""


def fill(words, width):
    """Return lines holding as many words each as fit, one space apart.

    A word longer than the width starts on a new line and is cut into pieces;
    the following words continue after the last one.
    """
    lines = []
    current = ""
    for word in words:
        joined = f"{current} {word}" if current else word
        if len(joined) <= width:
            current = joined
            continue
        if current:
            lines.append(current)
        *cut_off, current = cut(word, width)
        lines.extend(cut_off)
    if current:
        lines.append(current)
    return lines


def hang(start, words, room):
    """Return the words filled into the room behind start.

    Further lines begin under the first word.
    """
    first, *others = fill(words, room)
    return [start + first] + [" " * len(start) + line for line in others]


def cut(word, width):
    """Split a word into pieces of at most width characters.

    Every piece but the last is as long as the width and ends in "-". The
    width must be at least 2.
    """
    pieces = []
    while len(word) > width:
        pieces.append(word[:width - 1] + "-")
        word = word[width - 1:]
    return [*pieces, word]


def shorten(text, room):
    """Return the text as one line of at most room characters.

    A text that is too long ends in "..."; a room of three characters or less
    then holds only dots, and no room holds nothing.
    """
    if len(text) <= room:
        return text
    dots = "..."[:max(room, 0)]
    return text[:max(room - len(dots), 0)] + dots
