"""Errors a query can end in; their text is the message printed for it."""


class QueryError(Exception):
    pass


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
