"""The numbers of the headings."""

# The deepest level of a heading.
LEVELS = 3


class HeadingCounts:
    """One count for each level, running through the whole text."""

    def __init__(self):
        self.counts = [0] * LEVELS

    def next_number(self, level):
        """Count a heading of `level` and return its number, as `1.0.1`.

        The counts of the deeper levels start over.
        """
        self.counts[level - 1] += 1
        self.counts[level:] = [0] * (LEVELS - level)
        return ".".join(map(str, self.counts[:level]))
