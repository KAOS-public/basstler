"""Cuts a text that has to stay on one line."""


def shorten(text, room):
    """Return the text, ending in dots if it had to be cut to fit the room."""
    if len(text) <= room:
        return text
    if room <= 3:
        return "." * room
    return text[:room - 3] + "..."
