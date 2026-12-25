"""The history of changes, to take them back and bring them back one by one.

Everything that the program keeps is written with History.write. The writes of
one command are then committed together as one change.
"""

# Stands for the value of a key that the table did not have.
ABSENT = object()


def restore(table, key, value):
    """Give the key the value it had, or take it out if it was not there."""
    if value is ABSENT:
        del table[key]
    else:
        table[key] = value


def take_back(writes):
    """Undo the (table, key, old value) writes, the latest first.

    Return writes of the same form, which this function takes to redo them.
    """
    opposite = []
    for table, key, old in reversed(writes):
        opposite.append((table, key, table.get(key, ABSENT)))
        restore(table, key, old)
    return opposite


def switch_latest(source, target):
    """Take back the latest change of source and keep its opposite in target.

    Return the name of its command, or None if source is empty.
    """
    if not source:
        return None
    name, writes = source.pop()
    target.append((name, take_back(writes)))
    return name


class History:
    def __init__(self):
        self._changes = []  # (command name, writes), the latest last
        self._undone = []  # (command name, writes that redo), taken back last last
        self._writes = []  # (table, key, old value) of the change being made

    def write(self, table, key, value):
        """Set table[key] and remember what was there before."""
        self._writes.append((table, key, table.get(key, ABSENT)))
        table[key] = value

    def commit(self, name):
        """Make one change of all writes since the last one, even of none.

        After a new change, nothing that was taken back can be brought back.
        """
        self._changes.append((name, self._writes))
        self._writes = []
        self._undone.clear()

    def rollback(self):
        """Take back all writes since the last commit: they make no change."""
        take_back(self._writes)
        self._writes = []

    def undo(self):
        """Take back the latest change and return the name of its command.

        Return None if there is no change left.
        """
        return switch_latest(self._changes, self._undone)

    def redo(self):
        """Bring back the change taken back last, return the name of its command.

        Return None if there is nothing to bring back.
        """
        return switch_latest(self._undone, self._changes)
