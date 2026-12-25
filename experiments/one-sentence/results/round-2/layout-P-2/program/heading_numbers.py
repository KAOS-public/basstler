"""Count the headings of a text to give them numbers such as "1.0.1"."""

# The levels that a heading can have.
LEVELS = 3


class HeadingCounts:
    """One count for each level of heading, kept through the whole text."""

    def __init__(self):
        self._counts = [0] * LEVELS

    def next_number(self, level):
        """Count a heading of the level, 1 to LEVELS, and return its number.

        The deeper levels start again at 0.
        """
        self._counts[level - 1] += 1
        self._counts[level:] = [0] * (LEVELS - level)
        return ".".join(map(str, self._counts[:level]))
