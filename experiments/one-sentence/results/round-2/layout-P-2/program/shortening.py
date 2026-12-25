"""Make a text fit into its room."""

ELLIPSIS = "..."


def shorten(text, room):
    """Return the text, ending in dots if it is too long for its room."""
    if len(text) <= room:
        return text
    if room <= len(ELLIPSIS):
        return ELLIPSIS[:room]
    return text[:room - len(ELLIPSIS)] + ELLIPSIS
