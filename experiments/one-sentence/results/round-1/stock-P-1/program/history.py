"""The changes made so far, kept so that they can be taken back and redone."""

_ABSENT = object()  # stands for the value of a key that was not there


class History:
    """Every write to anything the program keeps goes through write()."""

    def __init__(self):
        self._changes = []  # (command, writes), the latest change last
        self._writes = []  # (mapping, key, old value) of the change under way
        # Like _changes, for what undo took back and redo can bring back.
        self._undone = []

    def write(self, mapping, key, value):
        """Set mapping[key] to the value, remembering what was there."""
        self._writes.append((mapping, key, mapping.get(key, _ABSENT)))
        mapping[key] = value

    def commit(self, command):
        """Count all writes since the last commit as one change by the command."""
        self._changes.append((command, self._writes))
        self._writes = []
        self._undone.clear()  # after a new change, nothing can be redone

    def rollback(self):
        """Take back all writes since the last commit."""
        _take_back(self._writes)
        self._writes = []

    def undo(self):
        """Take back the latest change and return its command, or None."""
        return _reverse_latest(self._changes, self._undone)

    def redo(self):
        """Make the change taken back last again; return its command, or None."""
        return _reverse_latest(self._undone, self._changes)


def _reverse_latest(source, target):
    """Reverse the last change of source and move it to target.

    Return its command, or None if source is empty.
    """
    if not source:
        return None
    command, writes = source.pop()
    target.append((command, _take_back(writes)))
    return command


def _take_back(writes):
    """Undo the writes, the latest first.

    Return the writes that this makes, so that taking those back redoes them.
    """
    reverse = []
    for mapping, key, old in reversed(writes):
        reverse.append((mapping, key, mapping.get(key, _ABSENT)))
        if old is _ABSENT:
            del mapping[key]
        else:
            mapping[key] = old
    return reverse
