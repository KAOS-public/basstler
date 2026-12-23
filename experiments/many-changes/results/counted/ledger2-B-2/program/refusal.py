class Refused(Exception):
    """A command is refused; `code` is the error code of the answer.

    `details` are further fields of that answer.
    """

    def __init__(self, code, **details):
        super().__init__(code)
        self.code = code
        self.details = details
