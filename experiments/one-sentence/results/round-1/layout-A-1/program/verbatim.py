"""The verbatim block: lines that are printed as they are written."""

from dataclasses import dataclass, field

from layout import BLANKS

TAB_SPACES = " " * 4
# The line that closes the block, once the blanks at its end are dropped.
END_LINE = ".end"


def written_form(line):
    """Return the line without blanks at its end and with tabs as spaces."""
    return line.rstrip(BLANKS).replace("\t", TAB_SPACES)


def is_end_line(line):
    """Tell whether the line closes a block that takes its lines as text."""
    return written_form(line) == END_LINE


@dataclass
class Verbatim:
    content: list = field(default_factory=list)
    name = ".verbatim"

    def inner_width(self, width):
        """Return the width inside; the lines are not laid out to it."""
        return width

    def lines(self, width):
        return self.content
