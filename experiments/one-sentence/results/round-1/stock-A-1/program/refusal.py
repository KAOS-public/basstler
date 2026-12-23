"""How a call is refused: the error it is answered with."""


class Refused(Exception):
    """The call cannot be carried out. The answer says why."""

    def __init__(self, error, **details):
        super().__init__(error, details)
        self.answer = {"error": error, **details}


def each_line(entries, action):
    """Apply the action to the entries of a list in order, return the results.

    A refusal caused by an entry also tells its line, counted from 1.
    """
    results = []
    for line, entry in enumerate(entries, start=1):
        try:
            results.append(action(entry))
        except Refused as refused:
            refused.answer["line"] = line
            raise
    return results
