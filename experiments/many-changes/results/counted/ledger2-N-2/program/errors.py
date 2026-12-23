class Refused(Exception):
    """A command that is not accepted; `code` is the error it answers with.

    `details` are further fields of that answer.
    """

    def __init__(self, code, **details):
        super().__init__(code)
        self.code = code
        self.details = details
