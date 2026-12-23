"""The box: a block with a frame around the blocks inside it."""

from dataclasses import dataclass, field

from layout import block_lines, shorten

# Taken from a content line by "| " and " |".
SIDES = 4
# Taken from a titled top line by "+- ", " " and "+".
TITLE_FRAME = 5


@dataclass
class Box:
    title: str
    content: list = field(default_factory=list)
    name = ".box"

    def inner_width(self, width):
        """Return the width that the blocks inside are laid out to."""
        return width - SIDES

    def lines(self, width):
        inner = self.inner_width(width)
        rows = block_lines(self.content, inner)
        framed = (f"| {line.ljust(inner)} |" for line in rows)
        return [self.top_line(width), *framed, border(width)]

    def top_line(self, width):
        if not self.title:
            return border(width)
        title = shorten(self.title, width - TITLE_FRAME)
        return f"+- {title} ".ljust(width - 1, "-") + "+"


def border(width):
    return "+" + "-" * (width - 2) + "+"
