"""Refusals. docs/requirements.md gives the order in which they apply."""


class Refused(Exception):
    """A command that is refused with an error code and changes nothing.

    `item` is the number the answer names when a command for several items was
    refused for one of them.
    """

    def __init__(self, code, item=None):
        super().__init__(code)
        self.code = code
        self.fields = {} if item is None else {"item": item}
