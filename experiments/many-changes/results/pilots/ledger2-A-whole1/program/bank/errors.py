"""Refusing commands."""


class Refused(Exception):
    """A command is refused; `details` are further fields of the answer."""

    def __init__(self, code, **details):
        super().__init__(code)
        self.code = code
        self.details = details

    def answer(self):
        return {"ok": False, "error": self.code, **self.details}


def require(condition, code):
    if not condition:
        raise Refused(code)
