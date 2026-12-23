"""Why a command is refused."""


class Refused(Exception):
    """Raised with an error code, before anything has been changed."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code
