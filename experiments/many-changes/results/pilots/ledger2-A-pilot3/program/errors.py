class Refused(Exception):
    """A command that is not accepted; `code` is the error it answers with.

    `at` is the position of the refused command in a batch, else None.
    """

    def __init__(self, code, at=None):
        super().__init__(code)
        self.code = code
        self.at = at
