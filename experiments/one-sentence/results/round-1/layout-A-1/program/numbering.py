"""The numbers of headings: one count for each level."""

from toc import LEVELS


class HeadingCounts:
    def __init__(self):
        # The count of level 1 first.
        self.counts = [0] * len(LEVELS)

    def next_number(self, level):
        """Count a heading of the level and return its number."""
        self.counts[level - 1] += 1
        self.counts[level:] = [0] * (len(self.counts) - level)
        return ".".join(map(str, self.counts[:level]))
