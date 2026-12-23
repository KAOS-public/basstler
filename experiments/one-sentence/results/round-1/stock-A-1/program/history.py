"""The changes made so far, so that they can be taken back and made again."""

import functools

from refusal import Refused

ABSENT = object()  # stands for the value of an entry that is not there


class History:
    """Keeps for each change how to restore what it overwrote.

    Whatever writes to kept data does so through here. What is written since
    the last commit makes up the next change.

    A restore is a function that puts an earlier value back and returns the
    restore that reverses this. So what was taken back can be brought back
    without running its command again, which a limit could refuse.
    """

    def __init__(self):
        self._changes = []  # (command, restores), the latest last
        self._taken_back = []  # the same, the one taken back last at the end
        self._restores = []  # of the change that is being made

    def write(self, mapping, key, value):
        """Set the entry of a mapping of kept data, noting how to restore it."""
        self._restores.append(put(mapping, key, value))

    def commit(self, command):
        """Close the change that the command of this name has made.

        What was taken back before cannot be brought back any more.
        """
        self._changes.append((command, self._restores))
        self._restores = []
        self._taken_back.clear()

    def roll_back(self):
        """Take back what was written since the last commit."""
        restore_all(self._restores)
        self._restores = []

    def undo(self):
        """Take back the latest change and return the name of its command.

        Raises Refused if there is none.
        """
        return reverse_latest(
            self._changes, self._taken_back, "nothing-to-undo")

    def redo(self):
        """Make the change taken back last again, return its command's name.

        Raises Refused if there is none.
        """
        return reverse_latest(
            self._taken_back, self._changes, "nothing-to-redo")


def put(mapping, key, value):
    """Set or, if the value is ABSENT, remove an entry of the mapping.

    Return the restore that puts back what was there before.
    """
    earlier = mapping.get(key, ABSENT)
    if value is ABSENT:
        del mapping[key]
    else:
        mapping[key] = value
    return functools.partial(put, mapping, key, earlier)


def reverse_latest(source, target, error):
    """Reverse the latest change of source and move it to target.

    Return the name of its command. Raises Refused with the error if source
    holds no change.
    """
    if not source:
        raise Refused(error)
    command, restores = source.pop()
    target.append((command, restore_all(restores)))
    return command


def restore_all(restores):
    """Run the restores, the one noted last first, and return their reverses.

    The reverses are listed in the order in which they were noted here, so
    that this function can run them in turn.
    """
    return [restore() for restore in reversed(restores)]
