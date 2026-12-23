"""The numbers of headings."""
from dataclasses import replace

# Headings have the levels from 1 to this.
DEEPEST = 3


class HeadingCounts:
    """One count for each heading level, for the numbered headings of a text."""

    def __init__(self):
        self.counts = [0] * DEEPEST

    def number(self, heading):
        """Count the heading and return it with its number before the title.

        The headings of the whole text must come in the order of the input.
        """
        level = heading.level
        self.counts[level - 1] += 1
        self.counts[level:] = [0] * (DEEPEST - level)
        number = ".".join(str(count) for count in self.counts[:level])
        return replace(heading, title=f"{number} {heading.title}")
