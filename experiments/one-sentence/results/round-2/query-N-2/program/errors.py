class QueryError(Exception):
    """A query that cannot be answered; the text is the message to print."""


class BadQuery(QueryError):
    def __init__(self):
        super().__init__("bad query")
