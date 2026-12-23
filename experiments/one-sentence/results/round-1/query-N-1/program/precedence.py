"""Putting operations and parentheses in order while a query is read.

The result is a list of steps, built without recursion, so that reading has no
limit on length or depth. An operation has a `strength`, the greater one binding
first, and a method `finish(steps)`, called when its right side has been read.
A function has the same method, called when its `)` has been read.
"""

from dataclasses import dataclass

from table import QueryError


@dataclass(frozen=True)
class Parenthesis:
    """A `(` that is still open, with the function it belongs to, if any."""

    function: object = None


class Pending:
    """The steps read so far, and what still waits for its right side or `)`."""

    def __init__(self):
        self.steps = []
        self._waiting = []

    def open_parenthesis(self, function=None):
        self._waiting.append(Parenthesis(function))

    def wait_for_right_side(self, operation):
        self._waiting.append(operation)

    def finish_operations(self, strength):
        """Finish the latest waiting operations of at least this strength."""
        waiting = self._waiting
        while (
            waiting
            and not isinstance(waiting[-1], Parenthesis)
            and waiting[-1].strength >= strength
        ):
            waiting.pop().finish(self.steps)

    def close_parentheses(self, tokens):
        """Consume every `)` here that closes a `(`."""
        while self._has_open_parenthesis() and tokens.accept(")"):
            self.finish_operations(0)
            function = self._waiting.pop().function
            if function is not None:
                function.finish(self.steps)

    def _has_open_parenthesis(self):
        return any(isinstance(waiting, Parenthesis) for waiting in self._waiting)

    def finish_all(self):
        """Return all steps; a `(` that is still open is an error."""
        self.finish_operations(0)
        if self._waiting:
            raise QueryError("bad query")
        return tuple(self.steps)
