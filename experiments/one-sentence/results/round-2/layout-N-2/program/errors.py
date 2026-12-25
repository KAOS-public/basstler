"""Errors in the text; each is reported as one line instead of the layout."""


class TextError(Exception):
    """A wrong line of the text; the message is the whole line to print."""

    def __init__(self, number, problem):
        super().__init__(f"line {number}: {problem}")
        self.number = number
