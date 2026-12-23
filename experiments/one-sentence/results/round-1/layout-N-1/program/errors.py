"""Errors in the input text."""


class TextError(Exception):
    """An error in the text; its message is the only line to print."""

    def __init__(self, line_number, message):
        super().__init__(f"line {line_number}: {message}")
        self.line_number = line_number
