"""The bank with `undo`, and with batches that change nothing when refused.

A command is taken back by building the bank anew from the commands before it, so whatever a command
changes is undone without code of its own. This needs all that the program remembers to be kept in
`Bank`, and every command to do the same whenever it is given after the same commands.
"""

from bank import ONLY_READING, Bank
from checks import Refused, given_by


class UndoableBank:
    def __init__(self):
        self._bank = Bank()
        self._done = []  # the accepted commands that do not only read and were not taken back, oldest first

    def execute(self, command):
        """The fields that an accepted command answers with."""
        if command.get("do") == "undo":
            return self._undo(command)
        try:
            answer = self._bank.execute(command)
        except Refused:
            if command.get("do") == "batch":
                self._rebuild()  # takes back what the commands before the refused one changed
            raise
        if command["do"] not in ONLY_READING:
            self._done.append(command)
        return answer

    def _undo(self, command):
        if not self._done:
            raise Refused("nothing_to_undo")
        given_by(command)  # needs no permission, but a name that is given must be a good one
        self._done.pop()
        self._rebuild()
        return {}

    def _rebuild(self):
        """Builds the bank anew from the commands that are done."""
        self._bank = Bank()
        for command in self._done:
            self._bank.execute(command)
