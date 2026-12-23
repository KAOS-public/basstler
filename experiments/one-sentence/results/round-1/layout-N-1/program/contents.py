"""Print lists of headings, such as the table of contents."""
from fill import shorten


def lay_out_contents(headings, deepest, width):
    """Return a line for each heading of the levels from 1 to deepest."""
    return [shorten(indented_title(heading), width)
            for heading in headings if heading.level <= deepest]


def indented_title(heading):
    """Return the title behind two spaces for each level below the first."""
    return "  " * (heading.level - 1) + heading.title
