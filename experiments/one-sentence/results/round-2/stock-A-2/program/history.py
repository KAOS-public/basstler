"""The changes made so far, kept in memory to be taken back and made again.

Whoever alters something that the program keeps notes how to restore it. The
notes made until a command is recorded form that command's change. Those of a
call that is refused are rolled back instead.

A change that was taken back is made again by repeating what made it. That is
possible until a new change is recorded, so the repetition always starts from
what the first run started from.
"""
from refusal import Refusal


class NothingToUndo(Refusal):
    """There is no change left to take back."""

    error = "nothing-to-undo"


class NothingToRedo(Refusal):
    """There is no change that was taken back and can be made again."""

    error = "nothing-to-redo"


def restore_all(restorers):
    """Run the restorers, the latest first."""
    for restore in reversed(restorers):
        restore()


class History:
    def __init__(self):
        self._changes = []  # (command, repeat, restorers), oldest first
        self._undone = []  # (command, repeat), the one taken back last at the end
        self._restorers = []  # those of the call now running

    def note(self, restore):
        """Remember a function that reverses the alteration about to be made."""
        self._restorers.append(restore)

    def record(self, command, repeat):
        """Keep everything noted since the last record as one new change.

        `repeat` is a function that makes this change again. What was taken back
        before can no longer be made again.
        """
        self._keep(command, repeat)
        self._undone.clear()

    def _keep(self, command, repeat):
        self._changes.append((command, repeat, self._restorers))
        self._restorers = []

    def roll_back(self):
        """Reverse everything noted since the last record."""
        restore_all(self._restorers)
        self._restorers = []

    def undo(self):
        """Take back the latest change and return the command that made it.

        Raise NothingToUndo if there is none.
        """
        if not self._changes:
            raise NothingToUndo
        command, repeat, restorers = self._changes.pop()
        restore_all(restorers)
        self._undone.append((command, repeat))
        return command

    def redo(self):
        """Make the change taken back last again and return its command.

        Raise NothingToRedo if there is none.
        """
        if not self._undone:
            raise NothingToRedo
        command, repeat = self._undone.pop()
        repeat()
        self._keep(command, repeat)
        return command
