"""The refusal that every part of the program answers with."""


class Refused(Exception):
    """A command that is not accepted; `code` says why.

    Any `details` are further fields of the answer.
    """

    def __init__(self, code, **details):
        super().__init__(code)
        self.code = code
        self.details = details
