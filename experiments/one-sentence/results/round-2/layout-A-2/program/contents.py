"""The headings of a text and the two lists of them: ".toc" and outline."""

from shortening import shorten

# The argument of ".toc" and the deepest level it lists; none lists all.
DEEPEST = {"": 3, "1": 1, "2": 2, "3": 3}


class Contents:
    """Collects the headings of one reading of a text and lists those of all.

    As ".toc" also lists the headings after it, a text is read twice: the
    second reading lists the headings that the first one found.
    """

    def __init__(self, headings_to_list=()):
        # Line number, level and full title of each heading so far.
        self.found = []
        self._to_list = headings_to_list

    def add(self, line_number, level, title):
        self.found.append((line_number, level, title))

    def listed(self, argument, width):
        """Return the lines of the list, or None if the argument is not allowed.

        A line too long for the width is shortened like any title.
        """
        if argument not in DEEPEST:
            return None
        return [shorten(indented(level, title), width)
                for _, level, title in self._to_list
                if level <= DEEPEST[argument]]


def outline(headings, width):
    """Return one line for each of the found headings, led by its line number.

    A line too long for the width is shortened like any title.
    """
    return [shorten(f"{line_number}: {indented(level, title)}", width)
            for line_number, level, title in headings]


def indented(level, title):
    """Return the title, two spaces before it for each level below the first.
    """
    return "  " * (level - 1) + title
