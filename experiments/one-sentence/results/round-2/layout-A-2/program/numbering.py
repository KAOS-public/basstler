"""The numbers of the headings, switched by ".numbering"."""


class Numbering:
    """Whether headings get numbers, and the count of each level.

    Blocks share it: neither the switch nor the counts end with a block.
    """

    def __init__(self):
        self.on = False
        self._counts = [0, 0, 0]  # From level 1 on.

    def numbered(self, level, title):
        """Return the title, with the next number before it if switched on."""
        if not self.on:
            return title
        self._counts[level - 1] += 1
        self._counts[level:] = [0] * (len(self._counts) - level)
        number = ".".join(map(str, self._counts[:level]))
        return f"{number} {title}"
