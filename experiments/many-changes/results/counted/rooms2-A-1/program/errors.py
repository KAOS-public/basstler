"""The refusal of a command."""


class Refused(Exception):
    """A command is refused; the argument is the error code of the answer."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code
