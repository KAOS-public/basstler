"""The refusal a command can end in."""


class Refused(Exception):
    """A command is refused; `code` is the error code of the answer.

    `at` is the position of the refused command in a batch, or else None.
    """

    def __init__(self, code, at=None):
        super().__init__(code)
        self.code = code
        self.at = at

    def answer(self):
        """The answer to the refused command."""
        where = {} if self.at is None else {"at": self.at}
        return {"ok": False, "error": self.code, **where}
