"""How a command is refused."""


class Refused(Exception):
    """Carries the error code and the further fields of the answer. Raise it before anything has been changed, or inside
    `Items.all_or_nothing`, which puts everything back."""

    def __init__(self, code, **fields):
        super().__init__(code)
        self.code = code
        self.fields = fields
