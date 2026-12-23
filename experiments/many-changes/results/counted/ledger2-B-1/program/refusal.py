"""The way a command is refused."""


class Refused(Exception):
    """A command is refused with the error code given to this exception.

    `details` are further fields of the answer.
    """

    def __init__(self, code, **details):
        super().__init__(code)
        self.code = code
        self.details = details
