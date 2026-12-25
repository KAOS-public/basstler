"""Errors that a query can report."""


class QueryError(Exception):
    """A query that cannot be answered; its text is the message to print."""


class BadQuery(QueryError):
    def __init__(self):
        super().__init__("bad query")


class UnknownTable(QueryError):
    def __init__(self, name):
        super().__init__(f"unknown table {name}")


class UnknownColumn(QueryError):
    def __init__(self, name):
        super().__init__(f"unknown column {name}")


class UnknownValue(QueryError):
    def __init__(self, name):
        super().__init__(f"unknown value {name}")


class NotANumber(QueryError):
    def __init__(self, text):
        super().__init__(f"not a number: {text}")


class DuplicateColumn(QueryError):
    def __init__(self, name):
        super().__init__(f"duplicate column {name}")
