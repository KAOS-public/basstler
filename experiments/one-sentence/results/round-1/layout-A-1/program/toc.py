"""The table of contents: a block that lists the headings of the whole text."""

from dataclasses import dataclass, field

from layout import indent, shorten

# The levels the list may be limited to, as they are written.
LEVELS = ("1", "2", "3")


@dataclass
class Toc:
    # The deepest level that is listed.
    max_level: int
    # All headings of the text; those after this block are added later on.
    headings: list = field(default_factory=list)

    def lines(self, width):
        return [
            shorten(indent(heading.level) + heading.title, width)
            for heading in self.headings
            if heading.level <= self.max_level
        ]
