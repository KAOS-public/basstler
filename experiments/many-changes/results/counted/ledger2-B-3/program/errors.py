"""How a command is refused."""


class Refused(Exception):
    """The command is not accepted; `code` is the error it answers with."""

    def __init__(self, code, at=None):
        super().__init__(code)
        self.code = code
        self.at = at  # in a batch, the position of the command refused
