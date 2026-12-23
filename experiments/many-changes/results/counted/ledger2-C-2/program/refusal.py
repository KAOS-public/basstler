"""How a command is refused."""


class Refused(Exception):
    """Raised before the refused command changes anything; `code` is the error that is answered.

    `at` is the position of the refused command in its batch, None outside of one.
    """

    def __init__(self, code, at=None):
        super().__init__(code)
        self.code = code
        self.at = at
