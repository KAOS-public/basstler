"""How a command is refused."""


class Refused(Exception):
    """A command that cannot be carried out. `code` is the error it is answered with."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code
