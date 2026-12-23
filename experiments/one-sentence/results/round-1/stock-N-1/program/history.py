"""What was changed, so that it can be taken back and made again.

Whatever the program keeps is kept in dicts and written only through `put`
and `remove`. That is all it takes for `undo` to work: each value written over is remembered.
Taking a change back remembers in the same way what it writes over, and so
`redo` is nothing but taking back that taking back.
"""

_MISSING = object()  # stands for "the dict had no such key"


class History:
    """The changes made so far, the latest last."""

    def __init__(self):
        self._changes = []  # (command, writes) for each change
        self._undone = []  # like _changes: what `redo` can bring back
        self._writes = []  # (table, key, old value) of the running command

    def put(self, table, key, value):
        """Set table[key] to the value, remembering what was there."""
        self._writes.append((table, key, table.get(key, _MISSING)))
        table[key] = value

    def remove(self, table, key):
        """Delete table[key] if it is there, remembering what was there."""
        if key in table:
            self._writes.append((table, key, table.pop(key)))

    def close_change(self, command):
        """Make all writes since the last change into one change.

        After a new change, nothing that was undone can be brought back.
        """
        self._undone.clear()
        self._changes.append((command, self._writes))
        self._writes = []

    def undo(self):
        """Take back the latest change and return its command, or None."""
        return _reverse_latest(self._changes, self._undone)

    def redo(self):
        """Make the change undone last again; return its command, or None."""
        return _reverse_latest(self._undone, self._changes)

    def discard(self):
        """Take back all writes since the last change."""
        _restore(self._writes)
        self._writes = []


def _reverse_latest(source, target):
    """Move the latest change of source, reversed, to target.

    Returns its command, or None if source holds no change.
    """
    if not source:
        return None
    command, writes = source.pop()
    target.append((command, _restore(writes)))
    return command


def _restore(writes):
    """Put back what was there before the writes, the latest first.

    Returns what this wrote over, as writes that can be restored in turn.
    """
    replaced = []
    for table, key, old in reversed(writes):
        replaced.append((table, key, table.get(key, _MISSING)))
        if old is _MISSING:
            del table[key]
        else:
            table[key] = old
    return replaced
