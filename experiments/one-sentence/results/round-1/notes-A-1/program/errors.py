"""The ways a command can fail, each with its message and exit code."""


class CommandError(Exception):
    """A failure that is printed in place of the result."""

    exit_code: int


class UsageError(CommandError):
    """The call is wrong."""

    exit_code = 2

    def __init__(self, message):
        super().__init__(f"usage: {message}")


class RecipeError(Exception):
    """A wrong line of a text."""

    def __init__(self, number, message):
        super().__init__(f"line {number}: {message}")
        self.number = number


class TextError(CommandError):
    """A text with wrong lines. As a message, it is the first of them."""

    exit_code = 1

    def __init__(self, wrong_lines):
        super().__init__(wrong_lines[0])
        self.wrong_lines = wrong_lines  # RecipeErrors, in text order


class CannotError(CommandError):
    """The text lacks what the call needs."""

    exit_code = 3

    def __init__(self, message):
        super().__init__(f"cannot: {message}")
