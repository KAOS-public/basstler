"""The quote: a block whose lines are marked, with an optional author below."""

from dataclasses import dataclass, field

from layout import block_lines, shorten

# Stands before every line of the quote; an empty line gets only the sign.
MARK = "> "
# Stands before the name of the author.
DASH = "-- "


@dataclass
class Quote:
    # Empty if no author is given.
    author: str
    content: list = field(default_factory=list)
    name = ".quote"

    def inner_width(self, width):
        """Return the width that the blocks inside are laid out to."""
        return width - len(MARK)

    def lines(self, width):
        inner = self.inner_width(width)
        rows = block_lines(self.content, inner) + self.author_lines(inner)
        return [mark(row) for row in rows]

    def author_lines(self, width):
        """Return the line that names the author, if there is one."""
        if not self.author:
            return []
        return [shorten(DASH + self.author, width).rjust(width)]


def mark(line):
    return MARK + line if line else MARK.rstrip()
