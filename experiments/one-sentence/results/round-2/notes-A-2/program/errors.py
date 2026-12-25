"""The ways a command can fail. Each error reads as the line to print."""


class CommandError(Exception):
    """A failure that ends a command; each kind has its own exit code."""

    exit_code: int


class LineError(Exception):
    """One wrong line of the text."""

    def __init__(self, number, message):
        super().__init__(f"line {number}: {message}")
        self.number = number


class TextError(CommandError):
    """The text is wrong. It reads as one line for each of its wrong lines."""

    exit_code = 1

    def __init__(self, wrong_lines):
        """Take the LineErrors, at least one, in the order of the text."""
        super().__init__("\n".join(map(str, wrong_lines)))
        self.wrong_lines = wrong_lines

    def first(self):
        """Return the error of the first wrong line alone."""
        return TextError(self.wrong_lines[:1])


class UsageError(CommandError):
    """The call is wrong."""

    exit_code = 2

    def __init__(self, message):
        super().__init__(f"usage: {message}")


class CannotError(CommandError):
    """The text lacks what the call needs."""

    exit_code = 3

    def __init__(self, message):
        super().__init__(f"cannot: {message}")
