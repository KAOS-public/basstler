"""Give an overview of the headings of a marked-up text."""

from render import DEFAULT_WIDTH, as_text, lay_out_whole
from toc import outline_lines


def outline(text, width=DEFAULT_WIDTH):
    """Return one line for each heading of the text or raise TextError."""
    headings, _parts = lay_out_whole(text, width)
    return as_text(outline_lines(headings, width))
