"""Shortens text that has to stay on one line."""

DOTS = "..."


def shorten(text, room):
    """Return the text, cut and ended by dots if it is longer than the room.

    A room that holds no more than the dots gets only dots, as many as fit.
    """
    if len(text) <= room:
        return text
    if room <= len(DOTS):
        return DOTS[:room]
    return text[:room - len(DOTS)] + DOTS
