"""The bank together with what led to it, so that commands can be taken back."""

from bank import Bank
from refusal import Refused


class Journal:
    """`bank` is always what the recorded commands make of a new bank."""

    def __init__(self):
        self.bank = Bank()
        self._requests = []  # accepted commands that do not only read, oldest first

    def record(self, request):
        self._requests.append(request)

    def undo(self, redo):
        """Forget the last command and `redo` the others on a new bank."""
        if not self._requests:
            raise Refused("nothing_to_undo")
        self._requests.pop()
        self.restore(redo)

    def restore(self, redo):
        """Make `bank` anew, without what was not recorded."""
        self.bank = Bank()
        for request in self._requests:
            redo(self.bank, request)
