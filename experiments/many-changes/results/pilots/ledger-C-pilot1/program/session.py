"""One run of the program: the bank and what can be taken back from it.

`undo` builds a new bank and gives it all accepted changing commands but the last one again. So it restores whatever
a command changed, also for commands added later, as long as a command's effect depends only on the bank and itself.
A batch that is refused part of the way is taken back in the same manner.
"""

from bank import Bank, Refused
from commands import READ_ONLY, carry_out


UNDO = "undo"


class Session:
    def __init__(self):
        self._bank = Bank()
        self._changes = []
        """The accepted commands that do not only read and have not been taken back, oldest first."""

    def answer(self, command):
        try:
            fields = self._perform(command)
        except Refused as refusal:
            position = {} if refusal.at is None else {"at": refusal.at}
            return {"ok": False, "error": str(refusal), **position}
        return {"ok": True, **fields}

    def _perform(self, command):
        name = command["do"]
        if name == UNDO:
            self._undo()
            return {}
        fields = self._carry_out(command)
        if name not in READ_ONLY:
            self._changes.append(command)
        return fields

    def _carry_out(self, command):
        try:
            return carry_out(self._bank, command)
        except Refused as refusal:
            # only a batch can be refused after it has changed something
            if refusal.at is not None:
                self._restore()
            raise

    def _undo(self):
        if not self._changes:
            raise Refused("nothing_to_undo")
        self._changes.pop()
        self._restore()

    def _restore(self):
        """Builds the bank anew from the accepted commands."""
        self._bank = Bank()
        for command in self._changes:
            carry_out(self._bank, command)
