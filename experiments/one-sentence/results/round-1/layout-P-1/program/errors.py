"""The errors that a text can have."""


class TextError(Exception):
    """A wrong line of the text; the message is the line to print."""

    def __init__(self, line_number, problem):
        super().__init__(f"line {line_number}: {problem}")


class BadName(Exception):
    """A word that is given as a name but is none; the message is the word."""
