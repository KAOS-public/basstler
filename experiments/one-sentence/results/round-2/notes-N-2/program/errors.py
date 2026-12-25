"""The ways a command can fail. lines holds what to print for a failure."""


class CommandError(Exception):
    """Base of all failures; each kind has its own exit code."""

    exit_code: int

    @property
    def lines(self):
        """The string form is the line to print, unless a kind has several."""
        return [str(self)]


class UsageError(CommandError):
    """The call is wrong."""

    exit_code = 2

    def __init__(self, message):
        super().__init__(f"usage: {message}")


class RecipeError(CommandError):
    """A line of the text is wrong."""

    exit_code = 1

    def __init__(self, number, message):
        super().__init__(f"line {number}: {message}")
        self.number = number


class TextError(CommandError):
    """The text is wrong: holds a RecipeError for every wrong line, in text order.

    The string form is that of the first of them.
    """

    exit_code = RecipeError.exit_code

    def __init__(self, wrong_lines):
        super().__init__(str(wrong_lines[0]))
        self.wrong_lines = wrong_lines

    @property
    def lines(self):
        return [str(error) for error in self.wrong_lines]


class CannotError(CommandError):
    """Call and text are right, but the text lacks what the call needs."""

    exit_code = 3

    def __init__(self, message):
        super().__init__(f"cannot: {message}")
