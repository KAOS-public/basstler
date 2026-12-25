"""Putting operators that are read between their sides into working order.

This needs no recursion, so there is no limit to the length of what is read or
to the depth of its parentheses.
"""
from errors import BadQuery


class OperatorStack:
    """The operators and "(" whose right side is still being read.

    An operator has a `strength`, at least 1, and `finish(steps)`, which is
    called as soon as its right side stands in `steps`.
    """

    def __init__(self, steps):
        self._steps = steps
        self._waiting = []
        self._open = 0  # the number of "(" among them

    def open(self):
        self._waiting.append("(")
        self._open += 1

    def wait(self, operator):
        self._waiting.append(operator)

    def finish_from(self, strength):
        """Finish the latest operators that are at least this strong."""
        waiting = self._waiting
        while (waiting and waiting[-1] != "("
               and waiting[-1].strength >= strength):
            waiting.pop().finish(self._steps)

    def close(self, tokens):
        """Read each ")" that closes one of the "("; any other is left."""
        while self._open and tokens.accept(")"):
            self.finish_from(0)
            self._waiting.pop()
            self._open -= 1

    def finish_all(self):
        self.finish_from(0)
        if self._waiting:  # a "(" that was never closed
            raise BadQuery()
