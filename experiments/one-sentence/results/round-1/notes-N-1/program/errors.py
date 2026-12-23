"""The ways a command can fail. Each error reads as the line to print."""


class CommandError(Exception):
    """A failure that ends the program; only the subclasses are raised."""

    exit_code: int


class UsageError(CommandError):
    """The call is wrong."""

    exit_code = 2

    def __init__(self, message):
        super().__init__(f"usage: {message}")


class RecipeError(CommandError):
    """A wrong line of a text."""

    exit_code = 1

    def __init__(self, line_number, message):
        super().__init__(f"line {line_number}: {message}")
        self.line_number = line_number


class EveryRecipeError(CommandError):
    """All wrong lines of a text, one printed line for each."""

    exit_code = RecipeError.exit_code

    def __init__(self, recipe_errors):
        super().__init__("\n".join(str(error) for error in recipe_errors))


class CannotError(CommandError):
    """Call and text are right, but the text lacks what the call needs."""

    exit_code = 3

    def __init__(self, message):
        super().__init__(f"cannot: {message}")
