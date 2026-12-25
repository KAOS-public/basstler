"""The ways in which a request can fail."""


class LineError(Exception):
    """A line of the member file is faulty; the text says why."""


class Refusal(Exception):
    """An argument asks for something that cannot be answered."""


class UsageError(Exception):
    """The program was started in a wrong way."""
